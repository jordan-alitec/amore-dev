from odoo import api, models


class IrConfigParameter(models.Model):
    _inherit = 'ir.config_parameter'

    @api.model
    def amore_mobile_apps_url(self, path_or_url, base_key='amore.mobile_apps_base_url'):
        value = (path_or_url or '').strip()
        if not value:
            return value
        if value.startswith(('http://', 'https://')):
            return value

        base_url = (self.sudo().get_param(base_key) or '').strip()
        if not base_url:
            return value

        return '%s/%s' % (base_url.rstrip('/'), value.lstrip('/'))
