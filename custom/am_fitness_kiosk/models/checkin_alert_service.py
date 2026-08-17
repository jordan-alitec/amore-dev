import calendar
from datetime import timedelta
import logging

from psycopg2 import OperationalError

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


_logger = logging.getLogger(__name__)


class MemberCheckin(models.Model):
    _inherit = "member.checkin"

    @api.model
    def _get_orange_alert_evaluators(self, phase):
        """Return pluggable Orange evaluators for a transaction phase.

        Rule implementations are registered by the later alert-rule tasks.
        R1 deliberately remains outside this registry.
        """
        if phase not in {"pre_effect", "post_effect"}:
            raise ValidationError(_("This alert evaluation phase is not supported."))
        if phase == "pre_effect":
            return (
                MemberCheckin._evaluate_o1_unpaid_invoices,
                MemberCheckin._evaluate_o2_birthday,
                MemberCheckin._evaluate_o3_package_thresholds,
                MemberCheckin._evaluate_o4_locker_thresholds,
                MemberCheckin._evaluate_o6_referral_rewards,
            )
        return (MemberCheckin._evaluate_o3_package_thresholds,)

    def _get_o1_unpaid_customer_invoices(self):
        """Return exact-member invoices matching the persisted O1 signal."""
        self.ensure_one()
        invoices = self.env["account.move"].search(
            [
                ("partner_id", "=", self.partner_id.id),
                ("company_id", "=", self.company_id.id),
                ("state", "=", "posted"),
                ("move_type", "=", "out_invoice"),
            ]
        )
        return invoices.filtered(
            lambda invoice: invoice.amount_residual > 0
            and not invoice.currency_id.is_zero(invoice.amount_residual)
        )

    def _evaluate_o1_unpaid_invoices(self):
        self.ensure_one()
        invoices = self._get_o1_unpaid_customer_invoices()
        if not invoices:
            return False
        has_overdue = any(
            invoice.invoice_date_due
            and invoice.invoice_date_due < self.business_date
            for invoice in invoices
        )
        count = len(invoices)
        return {
            "code": "O1",
            "staff_message": (
                "Member has multiple unpaid invoices."
                if count > 1
                else "Member has unpaid invoices."
            ),
            "safe_details": {
                "invoice_count": count,
                "has_overdue": has_overdue,
            },
            "occurrence_key": "checkin:%s:O1:invoices" % self.id,
            "condition_key": "member:%s:O1:unpaid" % self.partner_id.id,
            "evaluated_at": fields.Datetime.now(),
        }

    def _evaluate_o2_birthday(self):
        self.ensure_one()
        birthdate = self.partner_id.birthdate
        business_date = self.business_date
        if not birthdate or not business_date:
            return False
        birthday_month_day = (birthdate.month, birthdate.day)
        if birthday_month_day == (2, 29) and not calendar.isleap(
            business_date.year
        ):
            birthday_month_day = (2, 28)
        if birthday_month_day != (business_date.month, business_date.day):
            return False
        return {
            "code": "O2",
            "staff_message": "Member birthday today.",
            "safe_details": {"birthday_today": True},
            "occurrence_key": "checkin:%s:O2:birthday" % self.id,
            "condition_key": "member:%s:O2:birthday" % self.partner_id.id,
            "evaluated_at": fields.Datetime.now(),
        }

    def _evaluate_o3_package_thresholds(self):
        self.ensure_one()
        business_date = self.business_date
        if not business_date:
            return []
        warning_percent = self.company_id.kiosk_package_warning_percent
        post_effect_package_ids = []
        if self.env.context.get("am_fitness_kiosk_alert_phase") == "post_effect":
            post_effect_package_ids = self.env.context.get(
                "am_fitness_kiosk_o3_effect_package_ids", []
            )
        state_domain = [("state", "in", ("valid", "extended"))]
        if post_effect_package_ids:
            state_domain = [
                "|",
                ("state", "in", ("valid", "extended")),
                "&",
                ("state", "=", "done"),
                ("id", "in", post_effect_package_ids),
            ]
        packages = self.env["service.package"].sudo().search(
            [
                ("partner_id", "=", self.partner_id.id),
            ]
            + state_domain,
            order="id",
        )
        packages = packages.filtered(
            lambda package: package._is_eligible_for_branch(self.company_id)
        )
        results = []
        fitness_suspended = bool(
            self.partner_id._get_fitness_suspension_for_booking_date(
                business_date
            )
        )
        for package in packages:
            effective_start = package.start_date
            effective_expiry = package._get_effective_expiry_date()
            if effective_start and effective_start > business_date:
                continue
            if effective_expiry and effective_expiry < business_date:
                continue
            if package.division == "fitness" and fitness_suspended:
                continue

            quantity_triggered = False
            quantity_percent = None
            quantity_total = package.purchased_qty
            remaining_units = None
            if not package.product_id.unlimited and quantity_total > 0:
                remaining_units = max(0, min(package.qty, quantity_total))
                quantity_used = max(
                    0, min(quantity_total - package.qty, quantity_total)
                )
                quantity_triggered = (
                    100 * quantity_used >= warning_percent * quantity_total
                )
                quantity_percent = round(
                    100.0 * quantity_used / quantity_total, 2
                )

            duration_triggered = False
            duration_percent = None
            remaining_days = None
            if effective_start and effective_expiry:
                duration_total_days = (effective_expiry - effective_start).days
                if duration_total_days > 0:
                    duration_elapsed_days = max(
                        0,
                        min(
                            (business_date - effective_start).days,
                            duration_total_days,
                        ),
                    )
                    remaining_days = max(
                        0, (effective_expiry - business_date).days
                    )
                    duration_triggered = (
                        100 * duration_elapsed_days
                        >= warning_percent * duration_total_days
                    )
                    duration_percent = round(
                        100.0 * duration_elapsed_days / duration_total_days,
                        2,
                    )

            if not quantity_triggered and not duration_triggered:
                continue
            threshold_type = (
                "quantity_and_duration"
                if quantity_triggered and duration_triggered
                else "quantity"
                if quantity_triggered
                else "duration"
            )
            safe_details = {
                "package_name": package.product_id.name or package.name,
                "threshold_type": threshold_type,
            }
            if quantity_percent is not None:
                safe_details.update(
                    {
                        "usage_percent": quantity_percent,
                        "remaining_units": remaining_units,
                    }
                )
            if duration_percent is not None:
                safe_details.update(
                    {
                        "duration_percent": duration_percent,
                        "remaining_days": remaining_days,
                        "effective_start": fields.Date.to_string(
                            effective_start
                        ),
                        "effective_expiry": fields.Date.to_string(
                            effective_expiry
                        ),
                    }
                )
            results.append(
                {
                    "code": "O3",
                    "staff_message": "Package usage reached its threshold.",
                    "source_model": "service.package",
                    "source_res_id": package.id,
                    "safe_details": safe_details,
                    "occurrence_key": "checkin:%s:O3:service.package:%s"
                    % (self.id, package.id),
                    "condition_key": "member:%s:O3:package:%s:usage-%s"
                    % (self.partner_id.id, package.id, warning_percent),
                    "evaluated_at": fields.Datetime.now(),
                }
            )
        return results

    def _evaluate_o4_locker_thresholds(self):
        self.ensure_one()
        business_date = self.business_date
        if not business_date:
            return []
        warning_percent = self.company_id.kiosk_locker_warning_percent
        lockers = self.env["branch.locker"].sudo().search(
            [
                ("partner_id", "=", self.partner_id.id),
                (
                    "branch_locker_config_id.company_id",
                    "=",
                    self.company_id.id,
                ),
                ("blocked", "=", False),
            ],
            order="id",
        )
        results = []
        for locker in lockers:
            effective_start = locker.rental_start_date
            effective_expiry = locker.expiry_date
            if not effective_start or not effective_expiry:
                continue
            total_days = (effective_expiry - effective_start).days
            remaining_days = (effective_expiry - business_date).days
            if not (
                total_days > 0
                and remaining_days > 0
                and business_date >= effective_start
                and 100 * remaining_days <= warning_percent * total_days
            ):
                continue
            results.append(
                {
                    "code": "O4",
                    "staff_message": "Locker access is nearing expiry.",
                    "source_model": "branch.locker",
                    "source_res_id": locker.id,
                    "safe_details": {
                        "locker_identifier": (
                            locker.locker_id or locker.name or str(locker.id)
                        ),
                        "effective_start": fields.Date.to_string(
                            effective_start
                        ),
                        "effective_expiry": fields.Date.to_string(
                            effective_expiry
                        ),
                        "remaining_days": remaining_days,
                        "remaining_percent": round(
                            100.0 * remaining_days / total_days, 2
                        ),
                    },
                    "occurrence_key": "checkin:%s:O4:branch.locker:%s"
                    % (self.id, locker.id),
                    "condition_key": "member:%s:O4:locker:%s:remaining-%s"
                    % (self.partner_id.id, locker.id, warning_percent),
                    "evaluated_at": fields.Datetime.now(),
                }
            )
        return results

    def _evaluate_o5_first_package(self, package, won_transition=False):
        """Build O5 only from the consumed ``unused -> used`` fact."""
        self.ensure_one()
        package = package.exists().ensure_one()
        if not won_transition:
            return False
        if package.first_usage_checkin_id != self:
            return False
        first_package = self.env[
            "service.package"
        ]._get_first_qualifying_package(self.partner_id)
        if package != first_package:
            return False
        return {
            "code": "O5",
            "staff_message": "Member used their first qualifying package.",
            "source_model": "service.package",
            "source_res_id": package.id,
            "safe_details": {
                "package_name": package.product_id.name or package.name,
                "first_use_type": package.first_usage_type,
                "first_used_at": fields.Datetime.to_string(package.first_used_at),
            },
            "occurrence_key": "checkin:%s:O5:service.package:%s"
            % (self.id, package.id),
            "condition_key": "member:%s:O5:service.package:%s:first-use"
            % (self.partner_id.id, package.id),
            "evaluated_at": fields.Datetime.now(),
        }

    def _record_o5_first_package_use(self, package, won_transition=False):
        """Persist the post-effect evaluator in the effect savepoint."""
        self.ensure_one()
        result = self._evaluate_o5_first_package(
            package, won_transition=won_transition
        )
        if not result:
            return self.env["member.checkin.alert"]
        return self.env["member.checkin.alert"].sudo()._upsert_result(self, result)

    def _evaluate_o6_referral_rewards(self):
        self.ensure_one()
        voucher_sources = (
            ("referral.voucher", "referrer_id"),
            ("referral.member.voucher", "new_member_id"),
        )
        results = []
        for model_name, beneficiary_field in voucher_sources:
            voucher_model = self.env[model_name]
            vouchers = voucher_model.search(
                [(beneficiary_field, "=", self.partner_id.id)]
                + voucher_model._within_window_domain()
            )
            for voucher in vouchers:
                expiry = fields.Datetime.to_datetime(
                    voucher.sale_id.date_order
                ) + timedelta(days=30)
                results.append(
                    {
                        "code": "O6",
                        "staff_message": (
                            "Member has an unredeemed referral reward."
                        ),
                        "source_model": model_name,
                        "source_res_id": voucher.id,
                        "safe_details": {
                            "reward_label": (
                                voucher.referral_rule_id.name
                                or _("Referral reward")
                            ),
                            "reward_status": "available",
                            "reward_expiry": fields.Date.to_string(expiry.date()),
                        },
                        "occurrence_key": "checkin:%s:O6:%s:%s"
                        % (self.id, model_name, voucher.id),
                        "condition_key": "member:%s:O6:%s:%s"
                        % (self.partner_id.id, model_name, voucher.id),
                        "evaluated_at": fields.Datetime.now(),
                    }
                )
        return results

    def _run_orange_alert_phase(self, phase, evaluators=None):
        self.ensure_one()
        evaluators = (
            self._get_orange_alert_evaluators(phase)
            if evaluators is None
            else evaluators
        )
        # Alert persistence is a private scan-domain operation.  The alert
        # model intentionally has no kiosk-addon ACL for staff or ordinary
        # internal users; staff authorization belongs to the consuming addon.
        alert_model = self.env["member.checkin.alert"].sudo()
        persisted = alert_model
        evaluation_checkin = self.with_context(
            am_fitness_kiosk_alert_phase=phase
        )
        for evaluator in evaluators:
            try:
                evaluator_persisted = alert_model
                with self.env.cr.savepoint():
                    result = evaluator(evaluation_checkin)
                    results = (
                        result
                        if isinstance(result, (list, tuple))
                        else (result,)
                    )
                    for alert_result in results:
                        if not alert_result:
                            continue
                        if alert_result.get("code") == "R1":
                            raise ValidationError(
                                _("R1 cannot run as an Orange alert evaluator.")
                            )
                        evaluator_persisted |= alert_model._upsert_result(
                            self, alert_result
                        )
                persisted |= evaluator_persisted
            except OperationalError:
                # Odoo retries PostgreSQL concurrency failures with a fresh
                # transaction snapshot. Swallowing them here would silently
                # lose an otherwise valid alert occurrence.
                raise
            except Exception:
                _logger.error(
                    "Orange evaluator failed (%s)",
                    getattr(evaluator, "__name__", "unknown"),
                )
                continue
        return persisted
