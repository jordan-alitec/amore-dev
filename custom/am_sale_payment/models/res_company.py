from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class ResCompany(models.Model):
    _inherit = 'res.company'

    interco_account_id = fields.Many2one('account.account', string='Intercompany Contra Account',
                                         domain=[('deprecated', '=', False)], help='This account will be used in the intercompany transactions')
    interco_journal_id = fields.Many2one('account.journal', string='Intercompany Journal',)