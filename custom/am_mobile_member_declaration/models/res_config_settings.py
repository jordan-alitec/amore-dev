from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    mobile_member_declaration_api_auth = fields.Char(
        string='Admin Member API Authorization',
        config_parameter='amore.admin_member_api_auth',
    )
    mobile_member_declaration_api_timeout = fields.Integer(
        string='Admin Member API Timeout',
        config_parameter='amore.admin_member_api_timeout',
        default=15,
    )
