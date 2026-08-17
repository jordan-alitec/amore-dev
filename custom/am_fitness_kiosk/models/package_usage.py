from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class PackageUsage(models.Model):
    _inherit = 'package.usage'

    service_name = fields.Char(string="Services")
    member_checkin_id = fields.Many2one(
        "member.checkin", copy=False, index=True, ondelete="set null"
    )

    @api.model_create_multi
    def create(self, vals_list):
        vals_list = [dict(vals) for vals in vals_list]
        context_checkin_id = self.env.context.get(
            "am_fitness_kiosk_member_checkin_id"
        )
        has_context_origin = (
            "am_fitness_kiosk_member_checkin_id" in self.env.context
        )
        for vals in vals_list:
            checkin_id = (
                context_checkin_id
                if has_context_origin
                else vals.get("member_checkin_id")
            )
            if not checkin_id:
                if has_context_origin:
                    vals.pop("member_checkin_id", None)
                continue
            checkin = self.env["member.checkin"].sudo().browse(checkin_id).exists()
            partner_id = vals.get("partner_id")
            if len(checkin) == 1 and checkin.partner_id.id == partner_id:
                vals["member_checkin_id"] = checkin.id
            else:
                vals.pop("member_checkin_id", None)
        return super().create(vals_list)

    def _first_usage_type(self):
        self.ensure_one()
        explicit_type = self.env.context.get(
            "am_fitness_kiosk_first_usage_type"
        )
        if explicit_type:
            return explicit_type
        if "pt_booking_id" in self._fields and self.pt_booking_id:
            return "pt"
        if "therapy_order_id" in self._fields and self.therapy_order_id:
            return "wellness"
        if self._linked_class_booking():
            return "class"
        return "other"

    def _linked_class_booking(self):
        """Return the deterministic class booking that owns this usage."""
        self.ensure_one()
        return self.env["class.booking"].sudo().search(
            [
                ("package_usage_id", "=", self.id),
                ("partner_id", "=", self.partner_id.id),
            ],
            order="member_check_in_time, id",
            limit=1,
        )

    def _resolved_member_checkin(self):
        """Resolve a durable origin, including delayed class attendance."""
        self.ensure_one()
        if "am_fitness_kiosk_member_checkin_id" in self.env.context:
            # The private explicit origin describes the transaction currently
            # confirming a potentially reused draft. Never let a stale stored
            # origin win, and never fall back when the explicit origin fails
            # exact-partner validation.
            return self.service_package_id._validated_first_usage_checkin(
                self.env.context.get("am_fitness_kiosk_member_checkin_id")
            )
        checkin = self.service_package_id._validated_first_usage_checkin(
            self.member_checkin_id
        )
        if checkin:
            return checkin
        booking = self._linked_class_booking()
        if not booking:
            return checkin
        linked_checkin = self.env["member.checkin"].sudo().search(
            [
                ("partner_id", "=", self.partner_id.id),
                ("class_booking_ids", "in", booking.id),
                ("state", "=", "success"),
            ],
            order="first_scan_at, id",
            limit=1,
        )
        return self.service_package_id._validated_first_usage_checkin(
            linked_checkin
        )

    def button_confirm(self):
        self.ensure_one()
        is_service_draft = (
            self.state == "draft"
            and self.package_type == "service"
            and self.service_package_id
        )
        result = super().button_confirm()
        if not is_service_draft:
            return result
        checkin = self._resolved_member_checkin()
        if self.member_checkin_id != checkin:
            self.member_checkin_id = checkin.id or False
        self.service_package_id._mark_and_evaluate_first_use(
            self.start_datetime or fields.Datetime.now(),
            self._first_usage_type(),
            member_checkin=checkin,
        )
        return result
