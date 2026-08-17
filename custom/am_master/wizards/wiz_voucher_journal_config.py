from odoo import api, fields, models
import logging
_logger = logging.getLogger(__name__)


class WizVoucherJournalConfigLine(models.TransientModel):
    _name = 'wiz.voucher.journal.config.line'
    _description = 'Package Conversion Journal Config Line'

    wiz_id = fields.Many2one('wiz.voucher.journal.config', 'Wizard', ondelete='cascade')
    company_id = fields.Many2one('res.company', 'Company', readonly=True)
    company = fields.Integer('Company ID')
    journal = fields.Integer('Journal ID')
    voucher_journal_id = fields.Many2one(
        'account.journal',
        'Package Conversion Journal',
        domain="[('company_id', '=', company_id)]",
    )
    do_not_earn_loyalty = fields.Boolean('Do Not Earn Loyalty')

    @api.onchange('voucher_journal_id')
    def on_change_voucher_journal_id(self):
        self.ensure_one()
        self.journal = self.voucher_journal_id and self.voucher_journal_id.id or 0


class WizVoucherJournalConfig(models.TransientModel):
    _name = 'wiz.voucher.journal.config'
    _description = 'Package Conversion Journal Configuration Wizard'

    line_ids = fields.One2many('wiz.voucher.journal.config.line', 'wiz_id', 'Companies')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'line_ids' in fields_list:
            # sudo() on both company and journal to bypass multi-company record rules
            companies = self.env['res.company'].sudo().search([], order='name')
            Journal = self.env['account.journal'].sudo()
            res['line_ids'] = [
                (0, 0, {
                    'company_id': c.id,
                    'company': c.id,
                    'voucher_journal_id': c.voucher_journal_id.id or False,
                    'journal': c.voucher_journal_id.id or False,
                    'do_not_earn_loyalty': Journal.browse(c.voucher_journal_id.id).do_not_earn_loyalty
                                          if c.voucher_journal_id.id else False,
                })
                for c in companies
            ]
        return res

    def action_confirm(self):
        self.ensure_one()
        Company = self.env['res.company'].sudo()
        Journal = self.env['account.journal'].sudo()
        # sudo() on line_ids is critical: account.journal has multi-company record rules,
        # so reading line.voucher_journal_id without sudo returns an empty recordset
        # when the journal belongs to a company other than the current session company.
        for line in self.line_ids.sudo():
            journal = line.journal
            company = line.company
            _logger.info('Journal ID: %s', journal)
            _logger.info('Target Company ID: %s', company)
            Company.browse(company).write({'voucher_journal_id': journal})
            # target_company_id.with_company(target_company_id).write({'voucher_journal_id': journal})
            # Company.browse(line.company_id.id).write({'voucher_journal_id': journal_id})
            # if journal_id:
            #     Journal.browse(journal_id).write({'do_not_earn_loyalty': line.do_not_earn_loyalty})
        # Company.invalidate_model(['voucher_journal_id'])
        return {'type': 'ir.actions.act_window_close'}

    def action_cancel(self):
        return {'type': 'ir.actions.act_window_close'}
