from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizInvoicePayment(models.TransientModel):
    _inherit = 'wiz.invoice.payment'

    def action_confirm(self):
        """
        When an invoice is paid directly (not from sales order), - e.g. in the case of payment of an installment invoice,
        we create the corresponding commission lines
        """
        payment_ids = super(WizInvoicePayment, self).action_confirm()
        invoice_id = self.invoice_id
        payment_amount_lst = payment_ids.mapped('amount')
        payment_amount = sum(payment_amount_lst) if payment_amount_lst else 0.0
        if not payment_amount:
            return payment_ids

        sale_ids = invoice_id.line_ids.sale_line_ids.order_id
        if len(sale_ids) != 1:
            raise UserError('Unable to continue. The invoice is linked to multiple sales orders.')
        sale_id = sale_ids[0]

        untaxed_amount_coef = invoice_id.amount_untaxed / invoice_id.amount_total if invoice_id.amount_total else 0.0
        paid_untaxed_amount = payment_amount * untaxed_amount_coef
        sale_id._create_commission_lines(paid_untaxed_amount=paid_untaxed_amount, payment_ids=payment_ids)

        return payment_ids