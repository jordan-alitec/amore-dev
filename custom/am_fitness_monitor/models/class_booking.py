from odoo import api, fields, models


class ClassBooking(models.Model):
    _inherit = "class.booking"

    monitor_displayed = fields.Boolean("Displayed on Monitor", default=False)
    checkin_time = fields.Datetime("Check-in Time")

    @api.depends("state")
    def _compute_checked_in(self):
        for record in self:
            record.checked_in = record.state == "attended"

    def process_checkin(self, latitude=None, longitude=None):
        result = super().process_checkin(latitude, longitude)
        if result.get("success"):
            self.write(
                {
                    "checkin_time": fields.Datetime.now(),
                    "monitor_displayed": True,
                }
            )
        return result

    @api.model
    def check_in_all_bookings(self, partner_id, latitude=None, longitude=None):
        result = super().check_in_all_bookings(partner_id, latitude, longitude)
        if result.get("success"):
            bookings = self.search(
                [
                    ("partner_id", "=", partner_id),
                    ("state", "=", "attended"),
                    ("monitor_displayed", "=", False),
                ]
            )
            bookings.write(
                {
                    "checkin_time": fields.Datetime.now(),
                    "monitor_displayed": True,
                }
            )
        return result
