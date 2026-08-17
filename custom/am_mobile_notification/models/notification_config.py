from odoo import api, fields, models, _
from odoo.exceptions import UserError


class MobileNotificationConfig(models.Model):
    _name = "am.mobile.notification.config"
    _description = "Mobile Notification Configuration"

    name = fields.Char(
        string="Name",
        required=True,
        default="Mobile Notification Configuration",
    )
    active = fields.Boolean(string="Active", default=True)
    api_base_url = fields.Char(string="API Base URL", required=True)
    api_auth_type = fields.Selection(
        [
            ("none", "No Authentication"),
            ("header_token", "Header Token"),
            ("basic", "Basic Auth"),
        ],
        string="Authentication Type",
        default="header_token",
        required=True,
    )
    api_auth_token = fields.Char(string="Auth Token")
    api_auth_prefix = fields.Char(
        string="Auth Prefix",
        default="Bearer",
        help="Authorization prefix used with Auth Token, e.g. Bearer or Basic.",
    )
    api_basic_user = fields.Char(string="Basic Auth User")
    api_basic_password = fields.Char(string="Basic Auth Password")
    api_timeout = fields.Integer(
        string="HTTP Timeout (seconds)",
        default=10,
        help="Timeout used when calling the external notification API.",
    )

    @api.model
    def get_active_config(self):
        """Return the active configuration or raise a UserError."""
        config = self.search([("active", "=", True)], limit=1)
        if not config:
            raise UserError(
                _(
                    "No active mobile notification configuration found. "
                    "Please configure it in Mobile Notifications settings."
                )
            )
        if not config.api_base_url:
            raise UserError(_("The mobile notification API Base URL is not configured."))
        return config

