from odoo import fields, models


class WizJournalConfigSelector(models.TransientModel):
    _name = 'wiz.journal.config.selector'
    _description = 'Journal Configuration Selector'

    journal_type = fields.Selection([
        ('voucher', 'Package Conversion Journal'),
        ('deposit', 'Deposit Applied Journal'),
        ('payment_voucher', 'Payment Voucher Journal'),
    ], string='Configure', required=True, default='voucher')

    def action_open(self):
        self.ensure_one()
        if self.journal_type == 'voucher':
            model = 'wiz.voucher.journal.config'
            name = 'Voucher Journal Configuration'
        elif self.journal_type == 'deposit':
            model = 'wiz.deposit.journal.config'
            name = 'Deposit Journal Configuration'
        else:
            model = 'wiz.payment.voucher.journal.config'
            name = 'Payment Voucher Journal Configuration'

        return {
            'type': 'ir.actions.act_window',
            'name': name,
            'res_model': model,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_cancel(self):
        return {'type': 'ir.actions.act_window_close'}
