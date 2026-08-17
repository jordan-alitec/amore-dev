from odoo import api, fields, models, _
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    is_installment = fields.Boolean(string='Is a Bank Installment')
    installment_config_id = fields.Many2one('bank.installment.config', string='Installment Config')
    bank_fee_account_id = fields.Many2one('account.account', string='Bank Fee Account')
    payment_category_id = fields.Many2one('journal.payment.category', string='Payment Category')

    # DEPRECATED: is_voucher is no longer used. Kept for data compatibility; do not use in new code.
    is_voucher = fields.Boolean('Is an internal voucher journal', deprecated=True)
    # do_not_earn_loyalty is defined in am_loyalty/models/account_journal.py

    def _prepare_create_in_company_vals(self, company):
        self.ensure_one()
        return {
            'name': self.name,
            'type': self.type,
            'code': self.code,
            'company_id': company.id,
            'currency_id': self.currency_id.id or False,
            'payment_category_id': self.payment_category_id.id or False,
            # 'is_voucher': self.is_voucher,
            'is_installment': self.is_installment,
            'installment_config_id': self.installment_config_id.id or False,
            'do_not_earn_loyalty': self.do_not_earn_loyalty,
            # Account must belong to the target company, so keep it empty for follow-up setup.
            'bank_fee_account_id': False,
        }

    def action_create_in_all_companies(self):
        self.ensure_one()
        wizard = self.env['wiz.journal.create.companies'].create_from_journal(self)
        return {
            'type': 'ir.actions.act_window',
            'name': _('Create In All Companies'),
            'view_mode': 'form',
            'res_model': 'wiz.journal.create.companies',
            'target': 'new',
            'res_id': wizard.id,
        }

