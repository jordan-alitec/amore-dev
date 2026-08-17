from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizSelectFoc(models.TransientModel):
    _name = 'wiz.select.foc'
    _description = 'Wizard Select FOC'

    sale_id = fields.Many2one('sale.order', 'Sale Order')
    line_ids = fields.One2many('wiz.select.foc.line', 'wiz_id', 'Lines')
    discount_product_id = fields.Many2one('product.product', 'Discount Product')


class WizSelectFocLine(models.TransientModel):
    _name = 'wiz.select.foc.line'
    _description = 'Wizard select FOC line'

    wiz_id = fields.Many2one('wiz.select.foc', 'Wizard', ondelete='cascade')
    sale_line_id = fields.Many2one('sale.order.line', 'Sale line')
    product_id = fields.Many2one(related='sale_line_id.product_id', string='Product')
    qty = fields.Float(related='sale_line_id.product_uom_qty', string='Qty')
    price_unit = fields.Float(related='sale_line_id.price_unit', string='Price Unit')
    total = fields.Float(string='Subtotal')

    def button_apply(self):
        existing = self.wiz_id.sale_id.order_line.filtered(
            lambda l: l.product_id.is_foc_discount and l.sale_line_origin_id == self.sale_line_id
        )
        if existing:
            raise UserError('An FOC discount has already been applied to %s' % self.product_id.name)

        vals = {
            'product_id': self.wiz_id.discount_product_id.id,
            'name': 'Free of charge product: %s' % self.product_id.name,
            'product_uom_qty': 1,
            'price_unit': - self.price_unit,
            'sale_line_origin_id': self.sale_line_id.id
        }
        self.wiz_id.sale_id.write({'order_line': [(0, 0, vals)]})
        return