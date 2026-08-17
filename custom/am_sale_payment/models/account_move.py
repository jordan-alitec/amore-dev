from odoo import api, fields, models, _
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = 'account.move'

    interco_je_src = fields.Integer(
        string='Interco Source JE',
        help='Record ID of the payment journal entry in the branch that collected the cash (Company B)',
    )
    interco_je_dest = fields.Integer(
        string='Interco Destination JE',
        help='Record ID of the interco journal entry created in the invoice branch (Company A)',
    )
    interco_company_src = fields.Integer(
        string='Interco Source Company',
        help='Database ID of the company that collected the cash (Company B)',
    )
    interco_company_dest = fields.Integer(
        string='Interco Destination Company',
        help='Database ID of the company where the invoice was issued (Company A)',
    )

    amount_payable_this_invoice = fields.Float(string='Amount payable for this invoice')
    amount_payable_untaxed_this_invoice = fields.Float(string='Amount payable (untaxed) for this invoice')

    tax_collected_this_invoice = fields.Float(
        string='Tax collected for this invoice',
        compute='_compute_tax_collected_this_invoice',
        store=True,
    )

    @api.depends('amount_payable_this_invoice', 'amount_payable_untaxed_this_invoice')
    def _compute_tax_collected_this_invoice(self):
        for move in self:
            move.tax_collected_this_invoice = move.amount_payable_this_invoice - move.amount_payable_untaxed_this_invoice

    def button_multi_payment(self):

        res_id = self.env['wiz.invoice.payment'].create({
            'invoice_id': self.id,
            'amount': self.amount_residual,
            'currency_id': self.currency_id.id,
        })

        action = {
            'type': 'ir.actions.act_window',
            'name': 'Register Multiple Payments',
            'res_model': 'wiz.invoice.payment',
            'view_mode': 'form',
            'target': 'new',
            'res_id': res_id.id,
            }

        return action

    def action_cancel_payments(self):
        for move in self:
            if move.move_type not in ("out_invoice", "out_refund"):
                raise UserError(_("Cancel Payment is only allowed for customer invoices and refunds."))

            if move.payment_state == 'not_paid':
                raise UserError(_("No payments found to cancel."))

            payments = move._get_reconciled_payments()

            if not payments:
                raise UserError(_("No reconciled payments found."))

            for payment in payments:
                payment.line_ids.remove_move_reconcile()

                if payment.state == 'posted':
                    payment.action_draft()
                if payment.state == 'draft':
                    payment.action_cancel()
                    # payment.unlink()

    def _get_discount_lines(self):
        """
        Return invoice lines whose product is the discount product defined in config (sale.discount_product_id).
        """
        self.ensure_one()
        discount_product_str = self.env['ir.config_parameter'].sudo().get_param('sale.discount_product_id')
        if not discount_product_str:
            return self.env['account.move.line']
        discount_product_id = self.env['product.product'].browse(int(discount_product_str))
        if not discount_product_id.exists():
            return self.env['account.move.line']
        return self.invoice_line_ids.filtered(lambda l: l.product_id == discount_product_id)

    def _get_reconciled_payments(self):
        self.ensure_one()
        payments = self.env['account.payment']
        for line in self.line_ids:
            reconciles = line.matched_debit_ids + line.matched_credit_ids
            for reconcile in reconciles:
                payments |= reconcile.debit_move_id.payment_id
                payments |= reconcile.credit_move_id.payment_id
        return payments

    # def _post(self, soft=True):
    #     res = super(AccountMove, self)._post(soft=soft)
    #     for move in self.filtered(lambda r: r.journal_id.type == 'bank' and r.journal_id.is_installment):
    #         bank_account_id = move.journal_id.default_account_id
    #         bank_line_id = move.line_ids.filtered(lambda r: r.account_id == bank_account_id)
    #
    #         debit = bank_line_id.debit
    #         if not debit:
    #             continue
    #
    #         rate = move.journal_id.installment_config_id.rate / 100
    #         fee_account_id = move.journal_id.bank_fee_account_id
    #         fee_amount = round(debit * rate, 2)
    #         balance = debit - fee_amount
    #         name = bank_line_id.name
    #         move.state = 'draft'
    #         bank_line_id.debit = balance
    #         move.write({'line_ids': [(0, 0, {'account_id': fee_account_id.id, 'debit': fee_amount, 'credit': 0.0, 'name': 'Bank Fee'}),
    #                                  (0, 0, {'account_id': bank_account_id.id, 'debit': balance, 'name': name})],
    #                     'state': 'posted'})
    #     return res