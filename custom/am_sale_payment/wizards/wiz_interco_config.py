from odoo import api, fields, models
import logging

_logger = logging.getLogger(__name__)


class WizIntercoConfigLine(models.TransientModel):
    _name = 'wiz.interco.config.line'
    _description = 'Interco Config Line'

    wiz_id = fields.Many2one('wiz.interco.config', 'Wizard', ondelete='cascade')
    company_id = fields.Many2one('res.company', 'Company', readonly=True)
    company = fields.Integer('Company ID')
    interco_journal_id = fields.Many2one(
        'account.journal',
        string='Interco Journal',
        domain="[('company_id', '=', company_id)]",
    )
    interco_account_id = fields.Many2one(
        'account.account',
        string='Interco Contra Account',
        domain="[('company_id', '=', company_id), ('deprecated', '=', False)]",
    )
    journal = fields.Integer('Journal ID')
    account = fields.Integer('Account ID')

    @api.onchange('interco_journal_id')
    def _onchange_interco_journal_id(self):
        self.journal = self.interco_journal_id.id or 0

    @api.onchange('interco_account_id')
    def _onchange_interco_account_id(self):
        self.account = self.interco_account_id.id or 0


class WizIntercoConfig(models.TransientModel):
    _name = 'wiz.interco.config'
    _description = 'Interco Journal & Account Configuration Wizard'

    line_ids = fields.One2many('wiz.interco.config.line', 'wiz_id', 'Companies')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'line_ids' in fields_list:
            companies = self.env['res.company'].sudo().search([], order='name')
            res['line_ids'] = [
                (0, 0, {
                    'company_id': c.id,
                    'company': c.id,
                    'interco_journal_id': c.interco_journal_id.id or False,
                    'journal': c.interco_journal_id.id or False,
                    'interco_account_id': c.interco_account_id.id or False,
                    'account': c.interco_account_id.id or False,
                })
                for c in companies
            ]
        return res

    def action_confirm(self):
        self.ensure_one()
        Company = self.env['res.company'].sudo()
        for line in self.line_ids.sudo():
            _logger.info('Interco Journal ID: %s  Account ID: %s  Company ID: %s',
                         line.journal, line.account, line.company)
            Company.browse(line.company).write({
                'interco_journal_id': line.journal or False,
                'interco_account_id': line.account or False,
            })
        return {'type': 'ir.actions.act_window_close'}

    def action_cancel(self):
        return {'type': 'ir.actions.act_window_close'}


class WizJournalConfigSelectorInterco(models.TransientModel):
    _inherit = 'wiz.journal.config.selector'

    journal_type = fields.Selection(
        selection_add=[('interco', 'Interco Journal & Account')],
        ondelete={'interco': 'set default'},
    )

    def action_open(self):
        if self.journal_type == 'interco':
            return {
                'type': 'ir.actions.act_window',
                'name': 'Interco Configuration',
                'res_model': 'wiz.interco.config',
                'view_mode': 'form',
                'target': 'new',
            }
        return super().action_open()
