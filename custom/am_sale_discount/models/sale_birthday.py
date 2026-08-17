from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import datetime
import logging

_logger = logging.getLogger(__name__)

BIRTHDAY_PRODUCT_DISCOUNT = 30
SESSION_DISCOUNT = 50

class SaleBirthday(models.Model):
    _inherit = 'sale.order'

    birthday_period = fields.Boolean('Birthday Month', compute='_compute_birthday_period')

    @api.depends('partner_id')
    def _compute_birthday_period(self):
        partner_ids = self.mapped('partner_id')
        begin, end = self.env['res.partner'].current_month_dates()
        today = fields.Date.today()
        partner_birthday = [partner.id for partner in partner_ids if
                            (partner.birthdate and begin <= partner.birthdate.replace(year=today.year) <= end)]
        for sale in self:
            sale.birthday_period = sale.partner_id.id in partner_birthday

        return

    def _prepare_wiz_sale_package_line_vals(self, domain):
        if not self.birthday_period:
            return super(SaleBirthday, self)._prepare_wiz_sale_package_line_vals(domain)

        catalog_item_ids = self.env['product.product'].search(domain)
        birthday_session_claimed = self._birthday_session_claimed()

        vals_lst = []
        for product in catalog_item_ids:
            price = product.list_price

            if (product.detailed_type in ['product', 'consu'] and product.birthday_promo) or (
                    product.division == 'wellness' and not birthday_session_claimed and product.detailed_type == 'service' and (
                    product.birthday_promo and
                    product.am_type == 'booking' or (
                    product.am_type == 'service_package' and product.package_qty == 1))):
                birthday_promo_available = True
            else:
                birthday_promo_available = False

            vals_lst.append({'product_id': product.id,
                             'qty': 1,
                             'default_code': product.default_code,
                             'name': product.name,
                             'birthday_promo_available': birthday_promo_available,
                             'price': price})
        return vals_lst

    def _birthday_session_claimed(self):
        """
        For a singleton, check if there is any sales order from the same customer, where the birthday session has been claimed
        in the same year
        return: Boolean
        """
        self.ensure_one()
        partner_id = self.partner_id
        date_order = self.date_order
        claimed = partner_id._birthday_session_claimed(date_order.date())
        return claimed

    def _line_item_discount_used(self):
        res_ids = super(SaleBirthday, self)._line_item_discount_used()
        if not self.birthday_period:
            return res_ids

        # Only block item discounts if birthday promo was actually applied.
        # If birthday_period=True but no promo line exists, item discount is still allowed.
        birthday_promo_used = self.order_line.filtered(lambda r: r.am_line_type == 'birthday_promo')
        if not birthday_promo_used:
            return res_ids

        other_ids = self.order_line.filtered(lambda r: r.product_id.detailed_type in ['product', 'consu'] or r.am_line_type == 'birthday_promo')
        res_ids |= other_ids
        return res_ids


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    am_line_type = fields.Selection(selection_add=[('birthday_promo', 'Birthday Promo Claim')])

    def button_qty_add(self):
        self.ensure_one()
        if self.am_line_type == 'birthday_promo':
            raise UserError('Birthday promo already claimed for this line, you cannot modify the quantity')

        return super(SaleOrderLine, self).button_qty_add()

    def button_qty_deduct(self):
        self.ensure_one()
        if self.am_line_type == 'birthday_promo':
            raise UserError('Birthday promo already claimed for this line, you cannot modify the quantity')

        return super(SaleOrderLine, self).button_qty_deduct()