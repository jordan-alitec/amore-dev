import logging
import re

from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError

_logger = logging.getLogger(__name__)


class FitnessServicePackage(models.Model):
    _inherit = 'service.package'

    first_usage_state = fields.Selection(
        [("unknown", "Unknown"), ("unused", "Unused"), ("used", "Used")],
        copy=False,
        index=True,
    )
    first_used_at = fields.Datetime(copy=False, index=True)
    first_usage_checkin_id = fields.Many2one(
        "member.checkin", copy=False, index=True, ondelete="set null"
    )
    first_usage_type = fields.Selection(
        [
            ("class", "Class"),
            ("gym", "Gym"),
            ("pt", "Personal Training"),
            ("wellness", "Wellness"),
            ("other", "Other"),
        ],
        copy=False,
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Only genuinely new rows start as unused.

        The stored field deliberately has no SQL/ORM default: module upgrade
        must leave historical rows null so the migration can classify them as
        ``used`` or ``unknown``. Historical imports may opt into ``unknown``.
        """
        historical = self.env.context.get(
            "am_fitness_kiosk_historical_package", False
        )
        vals_list = [dict(vals) for vals in vals_list]
        for vals in vals_list:
            vals.setdefault(
                "first_usage_state", "unknown" if historical else "unused"
            )
        return super().create(vals_list)

    @api.model
    def _get_first_qualifying_package(self, member):
        """Return the deterministic first exact-owner package for O5."""
        member = member.exists().ensure_one()
        return self.sudo().search(
            [
                ("partner_id", "=", member.id),
                ("state", "!=", "cancelled"),
                ("refunded", "=", False),
                ("product_id.is_trial", "=", False),
                ("is_referral_gift", "=", False),
                ("tendered_amount", ">", 0),
                ("parent_package_id", "=", False),
            ],
            order="purchase_date, create_date, id",
            limit=1,
        )

    def _validated_first_usage_checkin(self, member_checkin=False):
        self.ensure_one()
        if not member_checkin:
            return self.env["member.checkin"]
        if isinstance(member_checkin, int):
            member_checkin = self.env["member.checkin"].sudo().browse(
                member_checkin
            )
        member_checkin = member_checkin.sudo().exists()
        if (
            len(member_checkin) != 1
            or member_checkin.partner_id != self.partner_id
        ):
            return self.env["member.checkin"]
        return member_checkin

    def _mark_first_use(self, used_at, usage_type, member_checkin=False):
        """Lock and irreversibly record one authoritative successful use.

        The boolean preserves the transition fact that cannot be reconstructed
        from the final row: only ``unused -> used`` returns true. A null legacy
        value is treated as ``unknown`` and therefore can never produce O5.
        """
        self.ensure_one()
        used_at = fields.Datetime.to_datetime(used_at) or fields.Datetime.now()
        usage_type = usage_type if usage_type in dict(
            self._fields["first_usage_type"].selection
        ) else "other"
        member_checkin = self._validated_first_usage_checkin(member_checkin)
        self.env.cr.execute(
            "SELECT id FROM service_package WHERE id = %s FOR UPDATE", [self.id]
        )
        self.invalidate_recordset(
            [
                "first_usage_state",
                "first_used_at",
                "first_usage_type",
                "first_usage_checkin_id",
            ]
        )
        previous_state = self.first_usage_state or "unknown"
        if previous_state == "used":
            return False
        self.write(
            {
                "first_usage_state": "used",
                "first_used_at": used_at,
                "first_usage_type": usage_type,
                "first_usage_checkin_id": member_checkin.id or False,
            }
        )
        return previous_state == "unused"

    def _mark_and_evaluate_first_use(
        self, used_at, usage_type, member_checkin=False
    ):
        """Consume the locked transition result at the successful boundary."""
        self.ensure_one()
        member_checkin = self._validated_first_usage_checkin(member_checkin)
        won_transition = self._mark_first_use(
            used_at, usage_type, member_checkin=member_checkin
        )
        if won_transition and member_checkin:
            member_checkin._record_o5_first_package_use(
                self, won_transition=won_transition
            )
        return won_transition

    def _is_eligible_for_branch(self, branch):
        """Return whether this package can be consumed at ``branch``."""
        self.ensure_one()
        branch = branch.exists().ensure_one()
        return not self.usage_branch_ids or branch.id in self.usage_branch_ids.ids

    @api.model
    def _get_usable_gym_package(self, member, branch, at_datetime):
        """Select the existing first usable gym package, filtered by branch."""
        member = member.exists().ensure_one()
        branch = branch.exists().ensure_one()
        packages = member._get_eligible_gym_packages(
            booking_date=at_datetime,
            company_id=False,
        )
        return packages.filtered(
            lambda package: package._is_eligible_for_branch(branch)
        )[:1]

    @api.model
    def _usable_gym_package_exists_sql(
        self, member_id_expression, branch, at_datetime
    ):
        """Return the canonical correlated package-existence predicate.

        The monitor owns its queue query, while kiosk owns the package rules
        used by both queue actionability and the Allow Gym grant primitive.
        """
        if not isinstance(member_id_expression, str) or not re.fullmatch(
            r"[a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*", member_id_expression
        ):
            raise ValidationError("Invalid package member expression.")
        branch = branch.exists().ensure_one()
        at_date = fields.Date.to_date(at_datetime or fields.Datetime.now())
        clause = """
            EXISTS (
                SELECT 1
                  FROM service_package package
                 WHERE package.partner_id = {member_id}
                   AND package.division = 'fitness'
                   AND package.state IN ('new', 'valid', 'extended')
                   AND package.qty > 0
                   AND (package.start_date IS NULL OR package.start_date <= %s)
                   AND (package.extended_date IS NULL OR package.extended_date >= %s)
                   AND (
                       NOT EXISTS (
                           SELECT 1
                             FROM res_company_service_package_rel branch_rel
                            WHERE branch_rel.service_package_id = package.id
                       )
                       OR EXISTS (
                           SELECT 1
                             FROM res_company_service_package_rel branch_rel
                            WHERE branch_rel.service_package_id = package.id
                              AND branch_rel.res_company_id = %s
                       )
                   )
                   AND (
                       package.state IN ('valid', 'extended')
                       OR NOT EXISTS (
                           SELECT 1
                             FROM service_package active_package
                            WHERE active_package.partner_id = {member_id}
                              AND active_package.division = 'fitness'
                              AND active_package.state IN ('valid', 'extended')
                              AND active_package.qty > 0
                       )
                   )
            )
        """.format(member_id=member_id_expression)
        return clause, [at_date, at_date, branch.id]

    def deduct_entry(self, latitude=None, longitude=None, date_stamp=None):
        """
        Deduct one entry from the package and create gym entry log
        """
        self.ensure_one()
        date_stamp = date_stamp or fields.Datetime.now()

        self.adjust_qty(-1)

        self.env['package.usage'].create({
            'service_package_id': self.id,
            'partner_id': self.partner_id.id,
            'deduction_date': date_stamp,
            'start_datetime': date_stamp,
            'amount': -1,
            'note': 'Gym access check-in via kiosk'
        })

        # Create gym entry log for monitor notifications
        entry_log = self.env['gym.entry.log'].create({
            'partner_id': self.partner_id.id,
            'service_package_id': self.id,
            'entry_time': date_stamp,
            'latitude': latitude or 0,
            'longitude': longitude or 0
        })

        _logger.info('Kiosk gym entry effect created')

        return True
