from odoo import api, fields, models


class ServicePackage(models.Model):
    _inherit = "service.package"

    # Hack - one2many fields can appear only once in a form view
    # as we want different tree views for wellness and fitness package, we call the
    # same one2many fields with two different names. One for each page (one for wellness, and one for PT)
    pt_usage_ids = fields.One2many('package.usage', 'service_package_id', string="PT Usages", readonly=True)
