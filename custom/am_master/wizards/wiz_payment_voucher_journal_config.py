from odoo import api, fields, models
import logging

_logger = logging.getLogger(__name__)


class WizPaymentVoucherJournalConfigLine(models.TransientModel):
    _name = 'wiz.payment.voucher.journal.config.line'
    _description = 'Payment Voucher Journal Config Line'

    wiz_id = fields.Many2one('wiz.payment.voucher.journal.config', 'Wizard', ondelete='cascade')
    company_id = fields.Many2one('res.company', 'Company', readonly=True)
    company = fields.Integer('Company ID')
    journal = fields.Integer('Journal ID')
    payment_voucher_journal_id = fields.Many2one(
        'account.journal',
        'Payment Voucher Journal',
        domain="[('company_id', '=', company_id)]",
    )

    @api.onchange('payment_voucher_journal_id')
    def _onchange_payment_voucher_journal_id(self):
        self.ensure_one()
        self.journal = self.payment_voucher_journal_id.id or 0


class WizPaymentVoucherJournalConfig(models.TransientModel):
    _name = 'wiz.payment.voucher.journal.config'
    _description = 'Payment Voucher Journal Configuration Wizard'

    line_ids = fields.One2many('wiz.payment.voucher.journal.config.line', 'wiz_id', 'Companies')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'line_ids' in fields_list:
            companies = self.env['res.company'].sudo().search([], order='name')
            res['line_ids'] = [
                (0, 0, {
                    'company_id': c.id,
                    'company': c.id,
                    'payment_voucher_journal_id': c.payment_voucher_journal_id.id or False,
                    'journal': c.payment_voucher_journal_id.id or False,
                })
                for c in companies
            ]
        return res

    def action_confirm(self):
        self.ensure_one()
        Company = self.env['res.company'].sudo()
        for line in self.line_ids.sudo():
            _logger.info('Payment Voucher Journal ID: %s  Company ID: %s', line.journal, line.company)
            Company.browse(line.company).write({'payment_voucher_journal_id': line.journal or False})
        return {'type': 'ir.actions.act_window_close'}

    def action_cancel(self):
        return {'type': 'ir.actions.act_window_close'}
