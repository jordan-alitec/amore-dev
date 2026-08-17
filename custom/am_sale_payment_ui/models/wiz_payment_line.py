from odoo import _, api, fields, models
from odoo.exceptions import UserError


def _payment_journal_domain(category, company=None):
    if not category:
        return [('id', '=', False)]

    domain = [('type', 'in', ['cash', 'bank'])]
    domain.append(('payment_category_id', '=', category.id))
    if company:
        domain.append(('company_id', '=', company.id))
    return domain


def _get_available_journals(env, category, company=None):
    return env['account.journal'].search(_payment_journal_domain(category, company), order='sequence, name, id')


def _apply_default_journal(line, available_journals):
    if not available_journals:
        line.journal_id = False
        return

    if line.journal_id not in available_journals:
        line.journal_id = available_journals[0]


def _delete_line_and_reload(line):
    wizard = line.wiz_id
    line.unlink()
    paid_amount = sum(wizard.line_ids.mapped('amount'))
    remaining_amount = wizard.amount - paid_amount
    wizard.payment_entry_amount = remaining_amount if remaining_amount > 0 else 0.0
    wizard._refresh_payment_selector()
    return {
        'type': 'ir.actions.act_window',
        'res_model': wizard._name,
        'view_mode': 'form',
        'res_id': wizard.id,
        'target': 'new',
    }


class WizSalePaymentLine(models.TransientModel):
    _inherit = 'wiz.sale.payment.line'

    available_journal_ids = fields.Many2many(
        'account.journal',
        compute='_compute_available_journal_ids',
        string='Available Payment Methods',
    )

    @api.depends('journal_category_id', 'wiz_id.sale_id.company_id')
    def _compute_available_journal_ids(self):
        for line in self:
            company = line.wiz_id.sale_id.company_id
            line.available_journal_ids = _get_available_journals(self.env, line.journal_category_id, company)

    @api.onchange('journal_category_id')
    def _onchange_journal_category_id_payment_ui(self):
        for line in self:
            company = line.wiz_id.sale_id.company_id
            domain = _payment_journal_domain(line.journal_category_id, company)
            available_journals = _get_available_journals(self.env, line.journal_category_id, company)
            line.available_journal_ids = available_journals
            _apply_default_journal(line, available_journals)
        return {'domain': {'journal_id': domain}}

    def action_delete_payment_line_ui(self):
        self.ensure_one()
        if self.is_applied_deposit_line:
            raise UserError(_('Applied customer deposit payment cannot be removed here.'))
        return _delete_line_and_reload(self)


class WizInvoicePaymentLine(models.TransientModel):
    _inherit = 'wiz.invoice.payment.line'

    available_journal_ids = fields.Many2many(
        'account.journal',
        compute='_compute_available_journal_ids',
        string='Available Payment Methods',
    )

    @api.depends('journal_category_id', 'wiz_id.invoice_id.company_id')
    def _compute_available_journal_ids(self):
        for line in self:
            company = line.wiz_id.invoice_id.company_id
            line.available_journal_ids = _get_available_journals(self.env, line.journal_category_id, company)

    @api.onchange('journal_category_id')
    def _onchange_journal_category_id_payment_ui(self):
        for line in self:
            company = line.wiz_id.invoice_id.company_id
            domain = _payment_journal_domain(line.journal_category_id, company)
            available_journals = _get_available_journals(self.env, line.journal_category_id, company)
            line.available_journal_ids = available_journals
            _apply_default_journal(line, available_journals)
        return {'domain': {'journal_id': domain}}

    def action_delete_payment_line_ui(self):
        self.ensure_one()
        return _delete_line_and_reload(self)
