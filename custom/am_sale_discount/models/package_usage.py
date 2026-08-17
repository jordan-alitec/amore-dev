from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import datetime
import logging

_logger = logging.getLogger(__name__)

SESSION_DISCOUNT = 50
ADDITIONAL_DISCOUNT = 10


class PackageUsage(models.Model):
    _inherit = 'package.usage'

    birthday_promo_claim = fields.Boolean('Anniversary Promo Claim', default=False)
    show_promo_claim = fields.Boolean('Show Promo Claim', compute='_compute_show_promo_claim')

    @api.depends('partner_id', 'product_activity_id', 'package_type', 'start_datetime')
    def _compute_show_promo_claim(self):
        for rec in self:

            if not rec.partner_id or rec.package_type == 'service':
                rec.show_promo_claim = False
                return

            promo_disallowed = rec.product_activity_id.birthday_discount_disallowed
            if promo_disallowed:
                rec.show_promo_claim = False
                continue

            begin, end = self.env['res.partner'].current_month_dates()
            today = fields.Date.today()
            is_partner_birthday = self.partner_id.birthdate and begin <= self.partner_id.birthdate.replace(
                year=today.year) <= end

            if not is_partner_birthday:
                rec.show_promo_claim = False
                continue

            promo_claimed = rec.partner_id._birthday_session_claimed(today)
            rec.show_promo_claim = not promo_claimed

    #TODO: To uncomment and redo

    # def _get_package_usage_price(self):
    #     self.ensure_one()
    #     _logger.info(f'getting package price: {self.birthday_promo_claim}')
    #
    #     if self.birthday_promo_claim:
    #         return self.partner_id._get_birthday_credit_package_deduction(self.credit_package_id, self.product_activity_id)
    #     else:
    #         return super(PackageUsage, self)._get_package_usage_price()

    #TODO: To uncomment and redo

    # def _confirm_credit_package(self):
    #     self.ensure_one()
    #     if not self.birthday_promo_claim:
    #         return super(PackageUsage, self)._confirm_credit_package()
    #
    #     if self.product_activity_id.birthday_discount_disallowed:
    #         raise UserError('Birthday Promo Disallowed for %s' % self.product_activity_id.name)
    #
    #     today = fields.Date.today()
    #     promo_claimed = self.partner_id._birthday_session_claimed(today)
    #     if promo_claimed:
    #         raise UserError('Birthday Promo already claimed')
    #
    #     return super(PackageUsage, self)._confirm_credit_package()