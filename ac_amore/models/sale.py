from odoo import models, fields, api


class Sale(models.Model):
    _inherit = 'sale.order'

    package_ids = fields.One2many(comodel_name='amore.package', string="Packages", inverse_name='sale_order_id')
