from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import time
import logging

_logger = logging.getLogger(__name__)


class TherapyOrder(models.Model):
    _inherit = 'therapy.order'

    is_birthday_month = fields.Boolean('is Birthday Month', compute='_compute_birthday_period')

    @api.depends('partner_id')
    def _compute_birthday_period(self):
        partner_ids = self.mapped('partner_id')
        begin, end = self.env['res.partner'].current_month_dates()
        today = fields.Date.today()
        partner_birthday = [partner.id for partner in partner_ids if
                            (partner.birthdate and begin <= partner.birthdate.replace(year=today.year) <= end)]
        for rec in self:
            rec.is_birthday_month = rec.partner_id.id in partner_birthday


class TherapyOrderLine(models.Model):
    _inherit = 'therapy.order.line'

    def _get_applicable_package_vals(self):
        """
        Extend the original method to include birthday discount flag
        """
        res = super(TherapyOrderLine, self)._get_applicable_package_vals()
        updated_res = []

        for line in res:
            vals = line[2]

            if vals['type'] == 'service' or self.qty != 1:
                vals['show_anniversary_promo'] = False

            if vals['type'] == 'credit':
                package_owner = vals.get('member_id', False)
                user = self.order_id.partner_id.id
                if package_owner != user or not all([package_owner, user]):
                    vals['show_anniversary_promo'] = False
                else:
                    credit_package_id = self.env['credit.package'].browse(vals.get('credit_package_id'))

                    res = credit_package_id._new_anniversary_promo_allowed()
                    product_activity_id = self.product_activity_id
                    benefit_category_id = product_activity_id.benefit_category_id
                    show_anniversary_promo = benefit_category_id.id in res
                    vals['show_anniversary_promo'] = show_anniversary_promo
            else:
                vals['show_anniversary_promo'] = False

            updated_res.append((0, 0, vals))
        return updated_res


class TherapyDeductionLine(models.Model):
    _inherit = 'therapy.deduction.line'

    use_birthday_discount = fields.Boolean('BD', help='Use Anniversary discount')
    benefit_category_id = fields.Many2one(related='product_activity_id.benefit_category_id', string='Benefit Category',
                                          store=True)
    allow_claim_birthday_discount = fields.Boolean('Allow Anniversary Promo', compute='_compute_birthday_promo_allowed')

    @api.depends('product_activity_id', 'type')
    def _compute_birthday_promo_allowed(self):
        activity_ids = self.mapped('product_activity_id')
        birthday_promo_allowed_ids = activity_ids.filtered(lambda r: not r.birthday_discount_disallowed)

        allowed_ids = self.filtered(lambda r: r.product_activity_id.id in birthday_promo_allowed_ids.ids and r.type != 'service')
        other_ids = self - allowed_ids

        for rec in allowed_ids:
            rec.allow_claim_birthday_discount = True
        for rec in other_ids:
            rec.allow_claim_birthday_discount = False

    def _prepare_vals_package_usage(self):
        self.ensure_one()
        vals = super(TherapyDeductionLine, self)._prepare_vals_package_usage()

        if self.use_birthday_discount:
            activity_id = self.product_activity_id
            category_id = activity_id.benefit_category_id
            if category_id:
                vals.update({'birthday_promo_claim': True,
                             'benefit_category_id': category_id.id,})
        return vals

    @api.depends('type', 'service_package_id', 'credit_package_id', 'product_activity_id', 'qty')
    def _compute_amount(self):
        res = super(TherapyDeductionLine, self)._compute_amount()
        for rec in self.filtered(lambda r: r.type == 'credit' and r.use_birthday_discount):
            activity_id = rec.product_activity_id
            anniversary_price = activity_id.get_anniversary_price()
            rec.amount = anniversary_price * rec.qty
        return res