from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import datetime
import logging

_logger = logging.getLogger(__name__)
SESSION_DISCOUNT = 50
ADDITIONAL_DISCOUNT = 10


class Partner(models.Model):
    _inherit = 'res.partner'

    @api.model
    def current_month_dates(self):
        """
        Helper function. Returns the first and last date of the current month.
        """
        today = fields.Date.today()
        begin = datetime.date(today.year, today.month, 1)
        next_month = begin.month < 12 and (begin.month + 1) or 1
        next_month_year = begin.month < 12 and begin.year or (begin.year + 1)
        end = datetime.date(next_month_year, next_month, 1) - datetime.timedelta(days=1)
        return begin, end

    def _birthday_session_claimed(self, date):
        """
        date: datetime.date
        For a singleton, given a date, returns True if the partner has already claimed the birthday session in the same year.
        Scans the sales orders and the package usages.
        """
        self.ensure_one()
        year_start = datetime.datetime(year=date.year - 1, month=12, day=31, hour=16)
        year_end = datetime.datetime(year=date.year, month=12, day=31, hour=16)

        # Check for sale orders
        order_domain = [('partner_id', '=', self.id),
                        ('date_order', '>', year_start),
                        ('date_order', '<=', year_end),
                        ('state', 'in', ['draft', 'sent', 'sale', ' done'])]

        this_year_order_ids = self.env['sale.order'].sudo().search(order_domain)
        domain = [('order_id', 'in', this_year_order_ids.ids), ('am_line_type', '=', 'birthday_promo'), ('product_uom_qty', '>', 0)]
        sale_line_ids = self.env['sale.order.line'].sudo().search(domain)
        sale_line_count = len(sale_line_ids)

        if sale_line_count != 0:
            return True
        else:
            return False

    def _get_birthday_credit_package_deduction(self, credit_package_id, activity_id):
        self.ensure_one()
        if activity_id.birthday_discount_disallowed:
            raise UserError('Birthday discount not allowed for this Service')

        begin, end = self.env['res.partner'].current_month_dates()
        today = fields.Date.today()
        is_partner_birthday = self.birthdate and begin <= self.birthdate.replace(
            year=today.year) <= end
        if not is_partner_birthday:
            return self._get_credit_package_deduction(credit_package_id, activity_id)

        birthday_session_claimed = self._birthday_session_claimed(today)
        if birthday_session_claimed:
            raise UserError('Birthday session already claimed')

        birthday_session_discount = self.env['ir.config_parameter'].sudo().get_param('birthday.session.discount')
        birthday_session_discount = birthday_session_discount and float(birthday_session_discount) or SESSION_DISCOUNT

        # Additional discount if the package discount is already the same (or more) than the birthday discount
        if credit_package_id.package_discount >= birthday_session_discount:
            birthday_session_discount += ADDITIONAL_DISCOUNT

        price = activity_id.get_default_price()
        discounted_price = round(price * (100 - birthday_session_discount) / 100, 2)
        _logger.info(f'Birthday price: {discounted_price}%')
        return discounted_price