from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class CreditPackage(models.Model):
    _inherit = 'credit.package'

    def _calculate_available_credit(self):
        self.ensure_one()
        sale_id = self.sudo().sale_id
        default_available_credit = super(CreditPackage, self)._calculate_available_credit()
        if not sale_id.ihp_id:
            return default_available_credit

        sale_amount = sale_id.amount_total
        if not sale_amount:
            return 0.0

        paid_invoice_ids = sale_id.invoice_ids.filtered(lambda x: x.payment_state == 'paid')
        paid_amount = paid_invoice_ids and sum(paid_invoice_ids.mapped('amount_total')) or 0.0

        # members are allowed to use 70% of the paid amount as credit when they use in-house payment plan
        if paid_amount < sale_amount:
            credit_usage_limit = (paid_amount / sale_amount) * default_available_credit * 0.7
        else:
            credit_usage_limit = default_available_credit

        return credit_usage_limit


class ServicePackage(models.Model):
    _inherit = 'service.package'

    def _calculate_available_qty(self):
        self.ensure_one()
        default_available_qty = super(ServicePackage, self)._calculate_available_qty()
        sale_id = self.sudo().sale_id
        if not sale_id.ihp_id:
            return default_available_qty

        sale_amount = sale_id.amount_total
        if not sale_amount:
            return 0.0

        paid_invoice_ids = sale_id.invoice_ids.filtered(lambda x: x.payment_state == 'paid')
        paid_amount = paid_invoice_ids and sum(paid_invoice_ids.mapped('amount_total')) or 0.0

        # members are allowed to use 70% of the paid amount as credit when they use in-house payment plan
        if paid_amount < sale_amount:
            qty_usage_limit = int((paid_amount / sale_amount) * default_available_qty * 0.7)
        else:
            qty_usage_limit = default_available_qty

        return qty_usage_limit




