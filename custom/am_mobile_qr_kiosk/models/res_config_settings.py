from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    kiosk_qr_redis_host = fields.Char(
        string="Kiosk QR Redis Host",
        config_parameter="am_kiosk_qr.redis_host",
        default="localhost",
    )
    kiosk_qr_redis_port = fields.Integer(
        string="Kiosk QR Redis Port",
        config_parameter="am_kiosk_qr.redis_port",
        default=6379,
    )
    kiosk_qr_redis_db = fields.Integer(
        string="Kiosk QR Redis DB",
        config_parameter="am_kiosk_qr.redis_db",
        default=0,
    )
    kiosk_qr_redis_password = fields.Char(
        string="Kiosk QR Redis Password",
        config_parameter="am_kiosk_qr.redis_password",
    )
    kiosk_qr_redis_ssl = fields.Boolean(
        string="Use Redis SSL/TLS",
        config_parameter="am_kiosk_qr.redis_ssl",
        default=True,
        help="Enable this for Redis/Valkey endpoints that require TLS, such as AWS serverless endpoints.",
    )
    kiosk_qr_ttl_seconds = fields.Integer(
        string="Kiosk QR Token TTL (seconds)",
        config_parameter="am_kiosk_qr.ttl_seconds",
        default=120,
        help="Token expiry in seconds. Effective range is clamped in backend.",
    )

    def set_values(self):
        res = super().set_values()
        self.env["ir.config_parameter"].sudo().set_param(
            "am_kiosk_qr.redis_ssl",
            "True" if self.kiosk_qr_redis_ssl else "False",
        )
        return res

    def get_values(self):
        res = super().get_values()
        ssl_raw = self.env["ir.config_parameter"].sudo().get_param(
            "am_kiosk_qr.redis_ssl",
            "True",
        )
        res.update(
            kiosk_qr_redis_ssl=str(ssl_raw).lower() in ("1", "true", "yes", "on")
        )
        return res
