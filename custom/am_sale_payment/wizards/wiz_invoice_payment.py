from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizInvoicePayment(models.TransientModel):
    _name = 'wiz.invoice.payment'
    _description = 'Register Multiple Payments on Invoice'

    invoice_id = fields.Many2one('account.move', 'Invoice')
    line_ids = fields.One2many('wiz.invoice.payment.line', 'wiz_id', 'Payment Lines')
    amount = fields.Monetary('Amount to pay')
    currency_id = fields.Many2one('res.currency', 'Currency')
    remaining_amount = fields.Monetary('Remaining', compute='_compute_amount')
    amount_paid = fields.Monetary('Amount Tendered', compute='_compute_amount')

    @api.depends('line_ids.amount', 'amount')
    def _compute_amount(self):
        amount_lst = self.line_ids.mapped('amount')
        amount_paid = amount_lst and sum(amount_lst) or 0.0
        self.amount_paid = amount_paid
        self.remaining_amount = self.amount - amount_paid

    def action_confirm(self):
        self.ensure_one()
        if self.remaining_amount > 0.0:
            raise UserError('The payment amount is insufficient.')

        payment_ids = self._create_payment()

        aml_ids = self.env['wiz.sale.payment']._get_line_to_reconcile(self.invoice_id, payment_ids)
        self.env['wiz.sale.payment'].reconcile(aml_ids)
        return payment_ids

    def _create_payment(self):
        payment_ids = self.env['account.payment']
        partner_id = self.invoice_id.partner_id
        voucher_journal = self.invoice_id.company_id.payment_voucher_journal_id
        for line in self.line_ids:
            if voucher_journal and line.journal_id == voucher_journal:
                ref = f"Voucher Number: {line.ref or ''}"
            else:
                ref = f"Approval: {line.ref or ''} | Last Digits: {line.last_digit or ''}"
            vals = {
                'payment_type': 'inbound',
                'partner_id': partner_id.id,
                'amount': line.amount,
                'currency_id': self.currency_id.id,
                'journal_id': line.journal_id.id,
                'ref': ref,
            }
            payment_id = self.env['account.payment'].create(vals)
            payment_id.action_post()
            payment_ids |= payment_id
        return payment_ids


class WizInvoicePaymentLine(models.TransientModel):
    _name = 'wiz.invoice.payment.line'
    _description = 'Wiz Invoice Payment Line'

    wiz_id = fields.Many2one('wiz.invoice.payment', 'Wizard', ondelete='cascade')
    journal_category_id = fields.Many2one('journal.payment.category', 'Payment Category')
    company_id = fields.Many2one(related='wiz_id.invoice_id.company_id', string='Company')
    journal_id = fields.Many2one('account.journal', 'Payment Method', domain="[('type', 'in', ['cash', 'bank']), ('company_id', '=', company_id)]")
    currency_id = fields.Many2one(related='wiz_id.currency_id', string='Currency')
    amount = fields.Monetary('Amount')
    ref = fields.Char('Approval Code')
    last_digit = fields.Char('Card 4 Digits')

