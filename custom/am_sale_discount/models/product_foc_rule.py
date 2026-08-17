from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)

DIVISION = [('wellness', 'Wellness'),
            ('fitness', 'Fitness'),
            ('pt', 'PT')]


class ProductFocRule(models.Model):
    _name = 'product.foc.rule'
    _description = 'Product FOC Rule'

    name = fields.Char(string='Name', required=True)
    product_ids = fields.Many2many('product.product', string='Products')
    brand_id = fields.Many2one('product.brand', string='Brand')
    division = fields.Selection(DIVISION, string='Division')

    @api.model
    def get_foc_product(self, product_ids):
        """Given a list of product.product ids, return a list of product.product that are eligible for FOC"""
        rec_ids = self.search([])
        allowed_brand = rec_ids.mapped('brand_id').ids
        allowed_division = rec_ids.mapped('division')
        allowed_product = rec_ids.mapped('product_ids').ids

        res_ids = product_ids.filtered(lambda r: r.id in allowed_product or r.brand_id.id in allowed_brand or r.division in allowed_division)
        return res_ids


