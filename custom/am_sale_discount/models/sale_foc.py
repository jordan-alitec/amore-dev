from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class ProductFoc(models.Model):
    _inherit = 'product.template'

    is_foc_discount = fields.Boolean('Is Discount for FOC')

class WizFilteredProduct(models.TransientModel):
    _inherit = 'wiz.filtered.product'

    def add_product(self):
        if not self.product_id.is_foc_discount:
            return super(WizFilteredProduct, self).add_product()

        sale_id = self.wiz_id.sale_id

        product_ids = sale_id.order_line.mapped('product_id')
        allowed_product = self.env['product.foc.rule'].get_foc_product(product_ids).ids
        if not allowed_product:
            raise UserError('No products in the current order can be FOC')

        foc_applied_ids = sale_id.order_line.filtered(
            lambda l: l.product_id.is_foc_discount and l.sale_line_origin_id
        ).mapped('sale_line_origin_id').ids

        eligible_lines = [
            r for r in sale_id.order_line
            if r.product_id.id in allowed_product and r.id not in foc_applied_ids
        ]
        if not eligible_lines:
            raise UserError('All eligible products on this order already have an FOC discount applied')

        vals = {
            'sale_id': sale_id.id,
            'discount_product_id': self.product_id.id,
            'line_ids': [(0, 0, {
                'sale_line_id': r.id,
                'total': r.price_subtotal
            }) for r in eligible_lines]
        }

        wiz_id = self.env['wiz.select.foc'].create(vals)
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Select FOC line',
            'view_mode': 'form',
            'res_model': 'wiz.select.foc',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id
        }
        return action
