from odoo import api, fields, models
import logging

_logger = logging.getLogger(__name__)


class WizJournalCreateCompanies(models.TransientModel):
    _name = 'wiz.journal.create.companies'
    _description = 'Preview Journal Creation In All Companies'

    journal_id = fields.Many2one('account.journal', required=True, readonly=True)
    line_ids = fields.One2many('wiz.journal.create.companies.line', 'wiz_id', string='Companies')
    note = fields.Text(readonly=True)

    @api.model
    def create_from_journal(self, journal):
        journal.ensure_one()
        line_vals = []
        companies = self.env['res.company'].sudo().search([])
        for company in companies.filtered(lambda item: item.id != journal.company_id.id):
            same_code = self.env['account.journal'].sudo().search([
                ('company_id', '=', company.id),
                ('code', '=', journal.code),
            ], limit=1)
            same_name = self.env['account.journal'].sudo().search([
                ('company_id', '=', company.id),
                ('name', '=', journal.name),
            ], limit=1)

            if same_code:
                status = 'skip'
                do_create = False
                reason = f'Code "{journal.code}" already used by "{same_code.name}"'
            elif same_name:
                status = 'create'
                do_create = True
                reason = f'Warning: journal named "{same_name.name}" already exists (different code: {same_name.code})'
            else:
                status = 'create'
                do_create = True
                reason = 'Ready to create'

            line_vals.append((0, 0, {
                'company_id': company.id,
                'status': status,
                'do_create': do_create,
                'reason': reason,
            }))

        note = ''
        if journal.is_installment:
            note = 'Installment bank fee account must be configured per company after creation.'

        return self.create({
            'journal_id': journal.id,
            'line_ids': line_vals,
            'note': note,
        })

    def action_confirm_create(self):
        self.ensure_one()
        journal = self.journal_id

        for line in self.line_ids.filtered(lambda item: item.status == 'create' and item.do_create):
            company = line.company_id
            existing = self.env['account.journal'].sudo().search([
                ('company_id', '=', company.id),
                ('code', '=', journal.code),
            ], limit=1)
            if existing:
                line.write({
                    'status': 'skip',
                    'reason': 'Same journal code already exists',
                })
                continue

            try:
                vals = journal._prepare_create_in_company_vals(company)
                self.env['account.journal'].with_company(company).with_context(
                    allowed_company_ids=[company.id]
                ).sudo().create(vals)
                line.write({
                    'status': 'created',
                    'reason': 'Created',
                })
            except Exception as err:
                _logger.warning(
                    "Unable to create journal %s for company %s: %s",
                    journal.code, company.name, err
                )
                line.write({
                    'status': 'failed',
                    'reason': str(err),
                })

        return {
            'type': 'ir.actions.act_window',
            'name': 'Create In All Companies',
            'view_mode': 'form',
            'res_model': self._name,
            'target': 'new',
            'res_id': self.id,
        }


class WizJournalCreateCompaniesLine(models.TransientModel):
    _name = 'wiz.journal.create.companies.line'
    _description = 'Journal Company Creation Preview Line'

    wiz_id = fields.Many2one('wiz.journal.create.companies', required=True, ondelete='cascade')
    company_id = fields.Many2one('res.company', required=True, readonly=True)
    do_create = fields.Boolean('Create', default=True)
    status = fields.Selection([
        ('create', 'Will Create'),
        ('skip', 'Skip'),
        ('created', 'Created'),
        ('failed', 'Failed'),
    ], required=True, readonly=True)
    reason = fields.Char(readonly=True)
