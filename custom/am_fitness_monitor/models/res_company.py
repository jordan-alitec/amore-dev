from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResCompany(models.Model):
    _inherit = "res.company"

    kiosk_monitor_active_hours = fields.Integer(
        string="Monitor Active Queue (hours)", default=24
    )
    kiosk_monitor_sync_page_size = fields.Integer(
        string="Monitor Sync Page Size", default=200
    )

    @api.constrains("kiosk_monitor_active_hours", "kiosk_monitor_sync_page_size")
    def _check_monitor_settings(self):
        for company in self:
            if company.kiosk_monitor_active_hours < 1:
                raise ValidationError(_("Monitor active hours must be positive."))
            if not 1 <= company.kiosk_monitor_sync_page_size <= 500:
                raise ValidationError(
                    _("Monitor sync page size must be between 1 and 500.")
                )
