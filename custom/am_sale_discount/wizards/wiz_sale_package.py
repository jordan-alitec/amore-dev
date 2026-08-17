from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)

SESSION_DISCOUNT = 50
BIRTHDAY_PRODUCT_DISCOUNT = 30

# Birthday promo code on wiz.sale.package
class WizSalePackage(models.TransientModel):
    _inherit = 'wiz.sale.package'

    birthday_promo_message = fields.Char('Birthday Promo Message') # deprecated (to be removed)

class WizFilteredProduct(models.TransientModel):
    _inherit = 'wiz.filtered.product'

    birthday_promo_available = fields.Boolean(string='Birthday promo available')

    def apply_birthday_promo(self):
        vals = self._prepare_vals_add_product()
        # vals['name'] = vals['name'] + '\n' + "(Birthday Promo Price)"

        if self.product_id.detailed_type in ['product', 'consu']:
            birthday_product_discount = self.env['ir.config_parameter'].sudo().get_param('birthday.product.discount')
            birthday_product_discount = birthday_product_discount and float(birthday_product_discount) or BIRTHDAY_PRODUCT_DISCOUNT

            vals['name'] = vals['name'] + '\n' + f"(Birthday Promo Price: %{birthday_product_discount:,.2f} discount)"
            vals['price_unit'] = self.product_id.list_price * (1 - birthday_product_discount/100)
        else:
            if self.qty > 1:
                raise UserError('Birthday promo is only available for 1 item')

            birthday_session_discount = self.env['ir.config_parameter'].sudo().get_param('birthday.session.discount')
            birthday_session_discount = birthday_session_discount and float(birthday_session_discount) or SESSION_DISCOUNT
            vals['name'] = vals['name'] + '\n' + f"(Birthday Promo Price: %{birthday_session_discount:,.2f} discount)"
            vals['price_unit'] = self.product_id.list_price * (1 - birthday_session_discount/100)
            vals['am_line_type'] = 'birthday_promo'

        self.env['sale.order.line'].create(vals)

