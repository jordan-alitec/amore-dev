from odoo import models, fields, api


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    def change_payment_journal(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Change Journal',
            'res_model': 'wiz.change.journal',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_payment_id': self.id,
                'default_current_journal_id': self.journal_id.id,
            },
        }
