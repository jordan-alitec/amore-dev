from odoo import api, fields, models
import logging
_logger = logging.getLogger(__name__)


class WizDepositJournalConfigLine(models.TransientModel):
    _name = 'wiz.deposit.journal.config.line'
    _description = 'Deposit Journal Config Line'

    wiz_id = fields.Many2one('wiz.deposit.journal.config', 'Wizard', ondelete='cascade')
    company_id = fields.Many2one('res.company', 'Company', readonly=True)
    company = fields.Integer('Company ID')
    journal = fields.Integer('Journal ID')
    deposit_journal_id = fields.Many2one(
        'account.journal',
        'Deposit Applied Journal',
        domain="[('company_id', '=', company_id)]",
    )
    do_not_earn_loyalty = fields.Boolean('Do Not Earn Loyalty')

    @api.onchange('deposit_journal_id')
    def on_change_deposit_journal_id(self):
        self.ensure_one()
        self.journal = self.deposit_journal_id and self.deposit_journal_id.id or 0
        self.do_not_earn_loyalty = (
            self.env['account.journal'].sudo().browse(self.deposit_journal_id.id).do_not_earn_loyalty
            if self.deposit_journal_id else False
        )


class WizDepositJournalConfig(models.TransientModel):
    _name = 'wiz.deposit.journal.config'
    _description = 'Deposit Journal Configuration Wizard'

    line_ids = fields.One2many('wiz.deposit.journal.config.line', 'wiz_id', 'Companies')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'line_ids' in fields_list:
            companies = self.env['res.company'].sudo().search([], order='name')
            Journal = self.env['account.journal'].sudo()
            res['line_ids'] = [
                (0, 0, {
                    'company_id': c.id,
                    'company': c.id,
                    'deposit_journal_id': c.deposit_journal_id.id or False,
                    'journal': c.deposit_journal_id.id or False,
                    'do_not_earn_loyalty': Journal.browse(c.deposit_journal_id.id).do_not_earn_loyalty
                                          if c.deposit_journal_id.id else False,
                })
                for c in companies
            ]
        return res

    def action_confirm(self):
        self.ensure_one()
        Company = self.env['res.company'].sudo()
        for line in self.line_ids.sudo():
            _logger.info('Deposit Journal ID: %s', line.journal)
            _logger.info('Target Company ID: %s', line.company)
            Company.browse(line.company).write({'deposit_journal_id': line.journal})
        return {'type': 'ir.actions.act_window_close'}

    def action_cancel(self):
        return {'type': 'ir.actions.act_window_close'}
