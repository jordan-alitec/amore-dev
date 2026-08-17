from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class ResCompany(models.Model):
    _inherit = 'res.company'

    # Helper function for the methods common to both service and credit packages

    def journal_entry_adj_package(self, package_id, amount, note=''):
        # deprecated method, do not use
        return

        # # Do not create journal entry if amount is 0
        # if amount == 0:
        #     return
        #
        # deferred_revenue_account_id = self.deferred_revenue_account_id
        # revenue_account_id = self.revenue_account_id
        # journal_id = self.misc_journal_id
        #
        # credit_account_id = amount < 0 and revenue_account_id or deferred_revenue_account_id
        # debit_account_id = amount < 0 and deferred_revenue_account_id or revenue_account_id
        #
        # entry_amount = abs(amount)
        #
        # package_type = type(package_id)
        # package_type_str = str(package_type)
        # package_type_str = 'service' if 'service' in package_type_str else 'credit'
        #
        # ref = [note, f'{package_id.id}'] if note else [f'{package_type_str} package, {package_id.id}']
        # ref = ', '.join(ref)
        # vals = {
        #     'journal_id': journal_id.id,
        #     'date': fields.Date.today(),
        #     'ref': ref,
        #     'line_ids': [
        #         (0, 0, {
        #             'name': ref,
        #             'account_id': debit_account_id.id,
        #             'partner_id': package_id.partner_id.id,
        #             'debit': entry_amount,
        #             'credit': 0,
        #         }),
        #         (0, 0, {
        #             'name': ref,
        #             'account_id': credit_account_id.id,
        #             'partner_id': package_id.partner_id.id,
        #             'debit': 0,
        #             'credit': entry_amount,
        #         }),
        #     ]
        # }
        # move_id = self.env['account.move'].create(vals)
        # move_id.action_post()
