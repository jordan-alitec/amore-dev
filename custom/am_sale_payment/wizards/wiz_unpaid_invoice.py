from odoo import api, fields, models, _
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizUnpaidInvoice(models.TransientModel):
    _name = 'wiz.unpaid.invoice'
    _description = 'List of Unpaid Invoices for a member'

    partner_id = fields.Many2one('res.partner', string='Member', required=True)
    line_ids = fields.One2many('wiz.unpaid.invoice.line', 'wiz_id', string='Invoices')

class WizPartnerInvoiceLine(models.TransientModel):
    _name = 'wiz.unpaid.invoice.line'
    _description = 'Invoice for a member'

    wiz_id = fields.Many2one('wiz.unpaid.invoice', string='Wizard')
    invoice_name = fields.Char(string='Invoice')
    invoice_date = fields.Date(string='Invoice Date')
    company_name = fields.Char(string='Branch name')
    unpaid_amount = fields.Float(string='Unpaid Amount')
    division = fields.Char(string='Division')

    def action_pay(self):
        """
        Call a wizard to register the payment of the invoice (which may be in another branch)
        """
        self.ensure_one()
        vals = {
            'partner_id': self.wiz_id.partner_id.id,
            'invoice_name': self.invoice_name,
            'amount': self.unpaid_amount,
            'branch_name': self.company_name,
        }
        wiz_id = self.env['wiz.other.branch.pay'].create(vals)
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Register Payment',
            'view_mode': 'form',
            'res_model': 'wiz.other.branch.pay',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id
        }
        return action



class WizOtherBranchPay(models.Model):
    _name = 'wiz.other.branch.pay'
    _description = 'Pay from other branch'

    partner_id = fields.Many2one('res.partner', string='Member', required=True)
    invoice_name = fields.Char(string='Invoice')
    amount = fields.Float(string='Amount')
    branch_name = fields.Char(string='Branch name')
    journal_id = fields.Many2one('account.journal', string='Journal')

    def action_confirm(self):
        """
        - Create a payment in the current branch.
        - Generate a JE to move the money in the current branch to the interco account
        - Generate a JE in the original branch to move the money from the interco account to the AR account
        - Reconcile the Invoice with the JE in the original branch
        """
        self.ensure_one()

        # Create the payment in the current branch
        payment_vals = {
            'payment_type': 'inbound',
            'partner_id': self.partner_id.id,
            'amount': self.amount,
            'journal_id': self.journal_id.id,
            'ref': f'Interco Payment - {self.invoice_name}, {self.branch_name}',
        }
        payment_id = self.env['account.payment'].create(payment_vals)

        # Reclass the payment to the interco account in the current branch
        misc_journal_id = self.env.company.interco_journal_id
        if not misc_journal_id:
            raise UserError('Please configure the Interco Journal in the company settings')

        current_interco_account_id = self.env.company.interco_account_id
        if not current_interco_account_id:
            raise UserError('Please configure the Interco Account in the company settings')

        msg = f'Interco Payment: {payment_id.name} for invoice {self.branch_name}, {self.invoice_name}'
        je_vals = {
            'journal_id': misc_journal_id.id,
            'company_id': self.env.company.id,
            'ref': payment_id.name,
            'line_ids': [
                (0, 0, {
                    'partner_id': self.partner_id.id,
                    'name': msg,
                    'account_id': self.partner_id.property_account_receivable_id.id,
                    'debit': self.amount,
                }),
                (0, 0, {
                    'partner_id': self.partner_id.id,
                    'name': msg,
                    'account_id': current_interco_account_id.id,
                    'credit': self.amount,
                }),
            ]
        }

        reclass_id = self.env['account.move'].create(je_vals)

        # Add a JE in the original to register the payment as an interco transaction
        original_company_id = self.env['res.company'].search([('name', '=', self.branch_name)], limit=1)
        original_interco_journal_id = original_company_id.interco_journal_id
        ref = f'Interco Payment from {self.env.company.name}, {payment_id.name} for {self.invoice_name}'
        je_vals = {
            'journal_id': original_interco_journal_id.id,
            'company_id': original_company_id.id,
            'ref': ref,
            'line_ids': [(0, 0, {
                'partner_id': self.partner_id.id,
                'name': ref,
                'account_id': original_company_id.interco_account_id.id,
                'debit': self.amount,
            }), (0, 0, {
                'partner_id': self.partner_id.id,
                'name': ref,
                'account_id': self.partner_id.with_company(original_company_id).property_account_receivable_id.id,
                'credit': self.amount,
            })]
        }
        interco_payment_id = self.env['account.move'].with_company(original_company_id).create(je_vals)

        # Post all the entries
        payment_id.action_post()
        reclass_id.action_post()
        interco_payment_id.action_post()

        ar_domain = [
            ('parent_state', '=', 'posted'),
            ('account_type', 'in', ('asset_receivable', 'liability_payable')),
            ('reconciled', '=', False),
        ]

        # Reconcile payment + reclass JE on AR in Company B
        b_ar_lines = (payment_id.line_ids | reclass_id.line_ids).filtered_domain(ar_domain)
        for account in b_ar_lines.account_id:
            b_ar_lines \
                .filtered_domain([('account_id', '=', account.id), ('reconciled', '=', False)]) \
                .reconcile()

        # Apply the interco JE to the invoice in Company A (Reconcile)
        invoice_id = self.env['account.move'].with_company(original_company_id).search(
            [('name', '=', self.invoice_name), ('company_id', '=', original_company_id.id)], limit=1)

        if not invoice_id:
            raise UserError(f'Invoice {self.invoice_name} not found in {original_company_id.name}')

        invoice_line_ids = invoice_id.line_ids.filtered_domain(ar_domain)
        interco_line_ids = interco_payment_id.line_ids.filtered_domain(ar_domain)
        to_reconcile_ids = invoice_line_ids | interco_line_ids
        for account in to_reconcile_ids.account_id:
            to_reconcile_ids \
                .filtered_domain([('account_id', '=', account.id), ('reconciled', '=', False)]) \
                .reconcile()

        # Cross-reference the two JEs and record company IDs
        reclass_id.write({
            'interco_je_dest': interco_payment_id.id,
            'interco_company_dest': original_company_id.id,
        })
        interco_payment_id.write({
            'interco_je_src': payment_id.id,
            'interco_company_src': self.env.company.id,
        })
        payment_id.write({
            'interco_reclass_je_id': reclass_id.id,
        })

        # Chatter on reclass JE in B: reference the interco JE in A
        reclass_id.message_post(
            body=_(
                'Interco cross-branch payment. Corresponding journal entry in <b>%(branch)s</b>: '
                '<b>%(je)s</b> (ID %(id)s)',
                branch=original_company_id.name,
                je=interco_payment_id.name,
                id=interco_payment_id.id,
            )
        )

        # Chatter on interco JE in A: reference the original payment in B
        interco_payment_id.message_post(
            body=_(
                'Interco cross-branch payment. Collected by <b>%(branch)s</b>. '
                'Original payment: <b>%(pay)s</b> (ID %(id)s)',
                branch=self.env.company.name,
                pay=payment_id.name,
                id=payment_id.id,
            )
        )
