from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
from dateutil.relativedelta import relativedelta
import logging

_logger = logging.getLogger(__name__)



class CreditPackage(models.Model):
    _inherit = 'credit.package'

    def button_migration_recompute(self):
        self.ensure_one()

        # compute the remaining credit
        valid_usage_ids = self.usage_ids.filtered(lambda r: r.state == 'used')
        amount_used_lst = valid_usage_ids.mapped('amount')
        amount_used = amount_used_lst and -1 * sum(amount_used_lst) or 0   # 'amount' in a package deduction is negative
        amount = self.original_amount - amount_used
        amount = amount if amount > 0 else 0

        # Compute the deferred amount
        deferred_amount = amount / self.original_amount * self.tendered_amount if self.original_amount else 0

        # apply deferred amount if less than 5 years
        today = fields.Date.today()
        max_date = self.start_date + relativedelta(years=5) if self.start_date else today
        if today >= max_date:
            unamortized_amount = 0
        else:
            unamortized_amount = deferred_amount

        vals = {'amount': amount,
                'unamortized_amount': unamortized_amount}
        self.write(vals)
        msg = 'Remaining credit and deferred amount recomputed'
        self.message_post(body=msg)