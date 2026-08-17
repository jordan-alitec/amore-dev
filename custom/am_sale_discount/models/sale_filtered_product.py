from odoo import api, fields, models
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)

SESSION_DISCOUNT = 50
BIRTHDAY_PRODUCT_DISCOUNT = 30


class SaleFilteredProduct(models.Model):
    _inherit = 'sale.filtered.product'

    birthday_promo_available = fields.Boolean(string='Birthday promo available')

    def apply_birthday_promo(self):
        self.ensure_one()
        vals = self._prepare_vals_add_product()

        if self.product_id.detailed_type in ['product', 'consu']:
            birthday_product_discount = self.env['ir.config_parameter'].sudo().get_param('birthday.product.discount')
            birthday_product_discount = birthday_product_discount and float(birthday_product_discount) or BIRTHDAY_PRODUCT_DISCOUNT

            vals['name'] = vals['name'] + '\n' + f"(Birthday Promo Price: %{birthday_product_discount:,.2f} discount)"
            vals['price_unit'] = self.product_id.list_price * (1 - birthday_product_discount / 100)
        else:
            if self.qty > 1:
                raise UserError('Birthday promo is only available for 1 item')

            birthday_session_discount = self.env['ir.config_parameter'].sudo().get_param('birthday.session.discount')
            birthday_session_discount = birthday_session_discount and float(birthday_session_discount) or SESSION_DISCOUNT
            vals['name'] = vals['name'] + '\n' + f"(Birthday Promo Price: %{birthday_session_discount:,.2f} discount)"
            vals['price_unit'] = self.product_id.list_price * (1 - birthday_session_discount / 100)
            vals['am_line_type'] = 'birthday_promo'

        self.env['sale.order.line'].create(vals)

    def add_product(self):
        """
        Override to handle FOC products — redirect to the FOC wizard instead of
        creating a normal sale order line when the product is flagged is_foc_discount.
        """
        if self.sale_id.stop_add_package:
            raise UserError('Cannot add a product: this sale order is locked.')
        if not self.product_id.is_foc_discount:
            return super(SaleFilteredProduct, self).add_product()

        sale_id = self.sale_id
        product_ids = sale_id.order_line.mapped('product_id')
        allowed_product = self.env['product.foc.rule'].get_foc_product(product_ids).ids
        if not allowed_product:
            raise UserError('No products in the current order can be FOC')

        vals = {
            'sale_id': sale_id.id,
            'discount_product_id': self.product_id.id,
            'line_ids': [(0, 0, {
                'sale_line_id': r.id,
                'total': r.price_subtotal
            }) for r in sale_id.order_line if r.product_id.id in allowed_product]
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
