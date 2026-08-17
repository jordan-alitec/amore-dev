from odoo import models, fields, api


class WizChangeJournal(models.TransientModel):
    _name = 'wiz.change.journal'
    _description = 'Change Payment Journal Wizard'

    payment_id = fields.Many2one('account.payment', string='Payment', required=True)
    current_journal_id = fields.Many2one('account.journal', string='Current Journal', readonly=True, domain=[('type', 'in', ['cash', 'bank'])])
    new_journal_id = fields.Many2one('account.journal', string='New Journal', required=True, domain=[('type', 'in', ['cash', 'bank'])])

    def button_confirm(self):
        self.ensure_one()
        payment = self.payment_id
        original_name = payment.name
        reconciled_invoices = payment.reconciled_invoice_ids
        payment.action_draft()
        if payment.move_id:
            payment.move_id.write({'posted_before': False})
        payment.write({'name': '/'})
        payment.write({'journal_id': self.new_journal_id.id})
        payment.write({'name': original_name})
        payment.action_post()
        if reconciled_invoices:
            (payment.move_id.line_ids + reconciled_invoices.line_ids).filtered(
                lambda l: l.account_id.account_type in ('asset_receivable', 'liability_payable') and not l.reconciled
            ).reconcile()
