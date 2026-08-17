from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class PackageUsage(models.Model):
    _inherit = 'package.usage'

    benefit_category_id = fields.Many2one('year.benefit.category', string='Benefit Category', ondelete='restrict')

    def _confirm_credit_package(self):
        res = super(PackageUsage, self)._confirm_credit_package()
        deduction_line_id = self.therapy_order_id.deduction_line_ids.filtered(lambda r: r.usage_id.id == self.id)[:1]
        if not deduction_line_id:
            return res

        if deduction_line_id.use_birthday_discount:
            original_amount = self.amount

            # Calculate the new amount
            activity_price = self.product_activity_id.get_anniversary_price()
            amount = -1 * self.qty * activity_price
            self.amount = amount

            # Update the amount in the credit package by reversing the original amount and applying the new amount
            self.credit_package_id.adjust_amount(-original_amount)
            self.credit_package_id.adjust_amount(amount)

        return res
