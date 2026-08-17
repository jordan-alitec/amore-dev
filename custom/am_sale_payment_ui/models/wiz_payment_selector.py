from markupsafe import Markup, escape

from odoo import api, fields, models, _
from odoo.exceptions import UserError


def _category_domain(company=None):
    domain = [
        ('payment_category_id', '!=', False),
        ('type', 'in', ['cash', 'bank']),
    ]
    if company:
        domain.append(('company_id', '=', company.id))
    return domain


def _journal_domain(category, company=None):
    domain = [
        ('payment_category_id', '=', category.id),
        ('type', 'in', ['cash', 'bank']),
    ]
    if company:
        domain.append(('company_id', '=', company.id))
    return domain


def _build_category_options(wizard, option_model, wiz_field, company=None):
    option_model.search([(wiz_field, '=', wizard.id)]).unlink()
    categories = wizard.env['account.journal'].read_group(
        _category_domain(company),
        ['payment_category_id'],
        ['payment_category_id'],
        orderby='payment_category_id',
    )
    category_ids = [row['payment_category_id'][0] for row in categories if row.get('payment_category_id')]
    selected_category = wizard.selected_journal_category_id
    if not selected_category and category_ids:
        selected_category = wizard.env['journal.payment.category'].browse(category_ids[0])
        wizard.selected_journal_category_id = selected_category

    for category in wizard.env['journal.payment.category'].browse(category_ids):
        option_model.create({
            wiz_field: wizard.id,
            'category_id': category.id,
            'name': category.name,
            'is_selected': category == selected_category,
        })
    return selected_category


def _build_method_options(wizard, option_model, wiz_field, company=None):
    option_model.search([(wiz_field, '=', wizard.id)]).unlink()
    if not wizard.selected_journal_category_id:
        return

    journals = wizard.env['account.journal'].search(
        _journal_domain(wizard.selected_journal_category_id, company),
        order='sequence, name, id',
    )
    for journal in journals:
        option_model.create({
            wiz_field: wizard.id,
            'journal_id': journal.id,
            'name': journal.name,
            'is_selected': journal == wizard.selected_journal_id,
        })


def _current_remaining_amount(wizard):
    paid_amount = sum(wizard.line_ids.mapped('amount'))
    remaining_amount = wizard.amount - paid_amount
    # Round to currency precision to avoid floating-point artefacts
    # (e.g. 680.16 - 500.0 = 180.15999... in IEEE-754, not 180.16)
    if wizard.currency_id:
        remaining_amount = wizard.currency_id.round(remaining_amount)
    return remaining_amount if remaining_amount > 0 else 0.0


def _prepare_payment_entry(wizard):
    if not wizard.payment_entry_amount:
        wizard.payment_entry_amount = _current_remaining_amount(wizard)


def _is_card_category(category):
    return (category.name or '').strip().upper() == 'CARDS'


def _selected_payment_summary(wizard):
    if not wizard.line_ids:
        return Markup('<div class="o_payment_ux_empty">No payment entered yet.</div>')

    rows = []
    for line in wizard.line_ids:
        rows.append(Markup("""
            <div class="o_payment_ux_selected_row">
                <div><span>Category</span><strong>{category}</strong></div>
                <div><span>Method</span><strong>{method}</strong></div>
                <div><span>Approval</span><strong>{approval}</strong></div>
                <div><span>Card 4 Digits</span><strong>{digits}</strong></div>
                <div><span>Amount</span><strong>{amount}</strong></div>
            </div>
        """).format(
            category=escape(line.journal_category_id.name or '-'),
            method=escape(line.journal_id.name or '-'),
            approval=escape(line.ref or '-'),
            digits=escape(line.last_digit or '-'),
            amount=escape(f"{wizard.currency_id.symbol or ''} {line.amount:,.2f}"),
        ))
    return Markup('').join(rows)


def _package_conversion_summary(wizard):
    if not wizard.package_conversion_ids:
        return Markup('<div class="o_payment_ux_empty">No package conversion applied.</div>')

    rows = []
    for line in wizard.package_conversion_ids:
        rows.append(Markup("""
            <div class="o_payment_ux_selected_row">
                <div><span>Package</span><strong>{package}</strong></div>
                <div><span>Product Code</span><strong>{product_code}</strong></div>
                <div><span>Converted Amount</span><strong>{converted_amount}</strong></div>
                <div><span>To Use With</span><strong>{to_use_with}</strong></div>
                <div><span>Applied Amount</span><strong>{applied_amount}</strong></div>
            </div>
        """).format(
            package=escape(line.package or '-'),
            product_code=escape(line.product_code or '-'),
            converted_amount=escape(f"{line.converted_amount_taxed:,.2f}"),
            to_use_with=escape(dict(line._fields['to_use_with'].selection).get(line.to_use_with, '-') or '-'),
            applied_amount=escape(f"{line.applied_amount_taxed:,.2f}"),
        ))
    return Markup('').join(rows)


def _reload_wizard_action(wizard):
    return {
        'type': 'ir.actions.act_window',
        'res_model': wizard._name,
        'view_mode': 'form',
        'res_id': wizard.id,
        'target': 'new',
    }


def _validate_payment_entry(wizard):
    if not wizard.selected_journal_id:
        raise UserError(_('Please select a payment method.'))

    if not _is_card_category(wizard.selected_journal_category_id):
        wizard.payment_entry_last_digit = False

    last_digit = (wizard.payment_entry_last_digit or '').strip()
    if last_digit and (len(last_digit) != 4 or not last_digit.isascii() or not last_digit.isdigit()):
        raise UserError(_('Card 4 Digits must be exactly 4 numeric digits.'))
    wizard.payment_entry_last_digit = last_digit or False

    if wizard.selected_journal_is_voucher and not (wizard.payment_entry_ref or '').strip():
        raise UserError(_('Please enter the Voucher Number.'))

    if wizard.payment_entry_amount <= 0:
        raise UserError(_('Please enter a payment amount greater than zero.'))

    remaining_amount = _current_remaining_amount(wizard)
    if wizard.payment_entry_amount > remaining_amount:
        raise UserError(_('The payment amount cannot exceed the remaining amount.'))


class WizSalePayment(models.TransientModel):
    _inherit = 'wiz.sale.payment'

    selected_journal_category_id = fields.Many2one('journal.payment.category', string='Selected Payment Category')
    selected_journal_id = fields.Many2one('account.journal', string='Selected Payment Method')
    selected_journal_is_voucher = fields.Boolean(
        compute='_compute_selected_journal_is_voucher',
    )
    payment_entry_ref = fields.Char('Approval Code')

    @api.depends('selected_journal_id', 'sale_id.company_id.payment_voucher_journal_id')
    def _compute_selected_journal_is_voucher(self):
        for wizard in self:
            company = wizard.sale_id.company_id
            wizard.selected_journal_is_voucher = (
                bool(wizard.selected_journal_id)
                and wizard.selected_journal_id == company.payment_voucher_journal_id
            )
    payment_entry_last_digit = fields.Char('Card 4 Digits')
    payment_entry_last_digit_enabled = fields.Boolean(
        compute='_compute_payment_entry_last_digit_enabled',
    )
    payment_entry_amount = fields.Monetary('Payment Amount', currency_field='currency_id')
    selected_payment_summary = fields.Html(
        'Selected Payment Summary',
        compute='_compute_selected_payment_summary',
        sanitize=False,
    )
    package_conversion_summary = fields.Html(
        'Package Conversion Summary',
        compute='_compute_package_conversion_summary',
        sanitize=False,
    )
    payment_category_option_ids = fields.One2many(
        'wiz.sale.payment.category.option',
        'wiz_id',
        string='Payment Categories',
    )
    payment_method_option_ids = fields.One2many(
        'wiz.sale.payment.method.option',
        'wiz_id',
        string='Payment Methods',
    )
    selected_payment_line_ids = fields.One2many(
        'wiz.sale.payment.line',
        'wiz_id',
        string='Selected Payments',
    )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._refresh_payment_selector()
        return records

    def _refresh_payment_selector(self):
        for wizard in self:
            company = wizard.sale_id.company_id
            _build_category_options(wizard, self.env['wiz.sale.payment.category.option'], 'wiz_id', company)
            _build_method_options(wizard, self.env['wiz.sale.payment.method.option'], 'wiz_id', company)
            if not wizard.payment_entry_last_digit_enabled:
                wizard.payment_entry_last_digit = False
            _prepare_payment_entry(wizard)

    @api.depends('selected_journal_category_id')
    def _compute_payment_entry_last_digit_enabled(self):
        for wizard in self:
            wizard.payment_entry_last_digit_enabled = _is_card_category(wizard.selected_journal_category_id)

    @api.depends('line_ids.journal_category_id', 'line_ids.journal_id', 'line_ids.ref', 'line_ids.last_digit', 'line_ids.amount')
    def _compute_selected_payment_summary(self):
        for wizard in self:
            wizard.selected_payment_summary = _selected_payment_summary(wizard)

    @api.depends('package_conversion_ids.package', 'package_conversion_ids.product_code',
                 'package_conversion_ids.converted_amount_taxed', 'package_conversion_ids.to_use_with',
                 'package_conversion_ids.applied_amount_taxed')
    def _compute_package_conversion_summary(self):
        for wizard in self:
            wizard.package_conversion_summary = _package_conversion_summary(wizard)

    def _select_payment_category(self, category):
        self.ensure_one()
        self.selected_journal_category_id = category
        self.selected_journal_id = False
        self._refresh_payment_selector()
        return _reload_wizard_action(self)

    def _select_payment_method(self, journal):
        self.ensure_one()
        self.selected_journal_id = journal
        self._refresh_payment_selector()
        return _reload_wizard_action(self)

    def action_enter_payment(self):
        self.ensure_one()
        _validate_payment_entry(self)
        self.write({
            'line_ids': [(0, 0, {
                'journal_category_id': self.selected_journal_id.payment_category_id.id,
                'journal_id': self.selected_journal_id.id,
                'ref': self.payment_entry_ref,
                'last_digit': self.payment_entry_last_digit,
                'amount': self.payment_entry_amount,
            })]
        })
        self.selected_journal_id = False
        self.payment_entry_ref = False
        self.payment_entry_last_digit = False
        self.payment_entry_amount = _current_remaining_amount(self)
        self._refresh_payment_selector()
        return _reload_wizard_action(self)

    def action_clear_payments(self):
        self.ensure_one()
        self.line_ids.filtered(lambda line: not line.is_applied_deposit_line).unlink()
        self.payment_entry_amount = _current_remaining_amount(self)
        self._refresh_payment_selector()
        return _reload_wizard_action(self)


class WizInvoicePayment(models.TransientModel):
    _inherit = 'wiz.invoice.payment'

    selected_journal_category_id = fields.Many2one('journal.payment.category', string='Selected Payment Category')
    selected_journal_id = fields.Many2one('account.journal', string='Selected Payment Method')
    selected_journal_is_voucher = fields.Boolean(
        compute='_compute_selected_journal_is_voucher',
    )
    payment_entry_ref = fields.Char('Approval Code')

    @api.depends('selected_journal_id', 'invoice_id.company_id.payment_voucher_journal_id')
    def _compute_selected_journal_is_voucher(self):
        for wizard in self:
            company = wizard.invoice_id.company_id
            wizard.selected_journal_is_voucher = (
                bool(wizard.selected_journal_id)
                and wizard.selected_journal_id == company.payment_voucher_journal_id
            )
    payment_entry_last_digit = fields.Char('Card 4 Digits')
    payment_entry_last_digit_enabled = fields.Boolean(
        compute='_compute_payment_entry_last_digit_enabled',
    )
    payment_entry_amount = fields.Monetary('Payment Amount', currency_field='currency_id')
    selected_payment_summary = fields.Html(
        'Selected Payment Summary',
        compute='_compute_selected_payment_summary',
        sanitize=False,
    )
    payment_category_option_ids = fields.One2many(
        'wiz.invoice.payment.category.option',
        'wiz_id',
        string='Payment Categories',
    )
    payment_method_option_ids = fields.One2many(
        'wiz.invoice.payment.method.option',
        'wiz_id',
        string='Payment Methods',
    )
    selected_payment_line_ids = fields.One2many(
        'wiz.invoice.payment.line',
        'wiz_id',
        string='Selected Payments',
    )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._refresh_payment_selector()
        return records

    def _refresh_payment_selector(self):
        for wizard in self:
            company = wizard.invoice_id.company_id
            _build_category_options(wizard, self.env['wiz.invoice.payment.category.option'], 'wiz_id', company)
            _build_method_options(wizard, self.env['wiz.invoice.payment.method.option'], 'wiz_id', company)
            if not wizard.payment_entry_last_digit_enabled:
                wizard.payment_entry_last_digit = False
            _prepare_payment_entry(wizard)

    @api.depends('selected_journal_category_id')
    def _compute_payment_entry_last_digit_enabled(self):
        for wizard in self:
            wizard.payment_entry_last_digit_enabled = _is_card_category(wizard.selected_journal_category_id)

    @api.depends('line_ids.journal_category_id', 'line_ids.journal_id', 'line_ids.ref', 'line_ids.last_digit', 'line_ids.amount')
    def _compute_selected_payment_summary(self):
        for wizard in self:
            wizard.selected_payment_summary = _selected_payment_summary(wizard)

    def _select_payment_category(self, category):
        self.ensure_one()
        self.selected_journal_category_id = category
        self.selected_journal_id = False
        self._refresh_payment_selector()
        return _reload_wizard_action(self)

    def _select_payment_method(self, journal):
        self.ensure_one()
        self.selected_journal_id = journal
        self._refresh_payment_selector()
        return _reload_wizard_action(self)

    def action_enter_payment(self):
        self.ensure_one()
        _validate_payment_entry(self)
        self.write({
            'line_ids': [(0, 0, {
                'journal_category_id': self.selected_journal_id.payment_category_id.id,
                'journal_id': self.selected_journal_id.id,
                'ref': self.payment_entry_ref,
                'last_digit': self.payment_entry_last_digit,
                'amount': self.payment_entry_amount,
            })]
        })
        self.selected_journal_id = False
        self.payment_entry_ref = False
        self.payment_entry_last_digit = False
        self.payment_entry_amount = _current_remaining_amount(self)
        self._refresh_payment_selector()
        return _reload_wizard_action(self)

    def action_clear_payments(self):
        self.ensure_one()
        self.line_ids.unlink()
        self.payment_entry_amount = _current_remaining_amount(self)
        self._refresh_payment_selector()
        return _reload_wizard_action(self)


class WizSalePaymentCategoryOption(models.TransientModel):
    _name = 'wiz.sale.payment.category.option'
    _description = 'Sale Payment Category Option'

    wiz_id = fields.Many2one('wiz.sale.payment', required=True, ondelete='cascade')
    category_id = fields.Many2one('journal.payment.category', required=True)
    name = fields.Char(required=True)
    is_selected = fields.Boolean()

    def action_select_category(self):
        self.ensure_one()
        return self.wiz_id._select_payment_category(self.category_id)


class WizSalePaymentMethodOption(models.TransientModel):
    _name = 'wiz.sale.payment.method.option'
    _description = 'Sale Payment Method Option'

    wiz_id = fields.Many2one('wiz.sale.payment', required=True, ondelete='cascade')
    journal_id = fields.Many2one('account.journal', required=True)
    name = fields.Char(required=True)
    is_selected = fields.Boolean()

    def action_select_method(self):
        self.ensure_one()
        return self.wiz_id._select_payment_method(self.journal_id)


class WizInvoicePaymentCategoryOption(models.TransientModel):
    _name = 'wiz.invoice.payment.category.option'
    _description = 'Invoice Payment Category Option'

    wiz_id = fields.Many2one('wiz.invoice.payment', required=True, ondelete='cascade')
    category_id = fields.Many2one('journal.payment.category', required=True)
    name = fields.Char(required=True)
    is_selected = fields.Boolean()

    def action_select_category(self):
        self.ensure_one()
        return self.wiz_id._select_payment_category(self.category_id)


class WizInvoicePaymentMethodOption(models.TransientModel):
    _name = 'wiz.invoice.payment.method.option'
    _description = 'Invoice Payment Method Option'

    wiz_id = fields.Many2one('wiz.invoice.payment', required=True, ondelete='cascade')
    journal_id = fields.Many2one('account.journal', required=True)
    name = fields.Char(required=True)
    is_selected = fields.Boolean()

    def action_select_method(self):
        self.ensure_one()
        return self.wiz_id._select_payment_method(self.journal_id)
