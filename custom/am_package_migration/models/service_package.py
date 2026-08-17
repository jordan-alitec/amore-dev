from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
from dateutil.relativedelta import relativedelta
import logging

_logger = logging.getLogger(__name__)


class ServicePackage(models.Model):
    _inherit = 'service.package'

    def button_migration_recompute(self):
        self.ensure_one()

        # Compute the remaining qty
        valid_usage_ids = self.usage_ids.filtered(lambda r: r.state == 'used')
        qty_used = valid_usage_ids.mapped('qty')
        qty_used = qty_used and -1 * sum(qty_used) or 0  # 'qty' in a package deduction is negative
        qty_remaining = self.purchased_qty - qty_used
        qty = qty_remaining if qty_remaining > 0 else 0

        # Compute the remaining deferred amount
        today = fields.Date.today()
        max_date = self.start_date + relativedelta(years=5) if self.start_date else today
        if today >= max_date:
            unamortized_amount = 0
        else:
            unamortized_amount = qty / self.purchased_qty * self.tendered_amount if self.purchased_qty else 0
        self.write({
            'qty': qty,
            'unamortized_amount': unamortized_amount})
        msg = 'Remaining qty and deferred amount recomputed'
        self.message_post(body=msg)





