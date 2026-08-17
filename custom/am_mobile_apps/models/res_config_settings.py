from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    mobile_apps_base_url = fields.Char(
        string='Mobile Apps Base URL',
        config_parameter='amore.mobile_apps_base_url',
    )
