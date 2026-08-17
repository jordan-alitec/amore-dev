from odoo import api, fields, models, _
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizSalePayment(models.TransientModel):
    _name = 'wiz.sale.payment'
    _description = 'Register Payment on Sales Order'

    sale_id = fields.Many2one('sale.order', 'Sale Order')
    partner_id = fields.Many2one(related='sale_id.partner_id', string='Customer')
    partner_email = fields.Char(related='sale_id.partner_id.email', string='Member Email')
    amount = fields.Monetary('Amount to pay')
    currency_id = fields.Many2one('res.currency', 'Currency')
    line_ids = fields.One2many('wiz.sale.payment.line', 'wiz_id', 'Payment Lines')
    remaining_amount = fields.Monetary('Remaining', compute='_compute_amount')
    amount_paid = fields.Monetary('Amount Tendered', compute='_compute_amount')

    @api.depends('line_ids.amount')
    def _compute_amount(self):
        amount_lst = self.line_ids.mapped('amount')
        amount_paid = amount_lst and sum(amount_lst) or 0.0
        self.amount_paid = amount_paid
        self.remaining_amount = self.amount - amount_paid

    def _process_payment(self):
        """Confirm sale, create invoice + payments, reconcile. Returns the invoice."""
        if self.remaining_amount != 0.0:
            raise UserError(_('The payment amount is not equal to the total amount'))

        self.sale_id.action_confirm()
        self.sale_id._validate_deliveries()         # Validate delivery orders
        invoice_id = self._create_invoice()         # Create the invoice
        payment_ids = self._create_payment()        # Create the payment(s)

        _logger.info(f'Payment created: {payment_ids}')

        line_ids = self._get_line_to_reconcile(invoice_id, payment_ids)
        self.reconcile(line_ids)                     # Reconcile the lines
        return invoice_id

    def _sale_order_action(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Order',
            'view_mode': 'form',
            'res_model': 'sale.order',
            'views': [(False, 'form')],
            'target': 'current',
            'res_id': self.sale_id.id,
        }

    def action_confirm(self):
        self._process_payment()
        return self._sale_order_action()

    def action_confirm_and_email(self):
        if not self.partner_id.email:
            raise UserError(_(
                'The customer "%s" does not have an email address. '
                'Please set one before sending the receipt by email.'
            ) % self.partner_id.name)

        invoice_id = self._process_payment()
        if not invoice_id.company_id.email:
            _logger.info(
                'Skipping sale receipt email for invoice %s because company %s has no email configured.',
                invoice_id.name,
                invoice_id.company_id.display_name,
            )
            return self._sale_order_action()

        template = self.env.ref('amore_print.mail_template_sale_payment_receipt', raise_if_not_found=False)
        if not template:
            raise UserError(_('Receipt email template not found. Please contact your administrator.'))
        template.send_mail(invoice_id.id, force_send=True)

        return self._sale_order_action()

    def _create_invoice(self):
        move_ids = self.sale_id._create_invoices()
        invoice_id = len(move_ids) == 1 and move_ids[0]
        if not invoice_id:
            raise UserError(_('Unable to continue. Check that this Sales Order can be invoiced'))

        # Set the invoice date due to the invoice date
        invoice_date = invoice_id.invoice_date
        invoice_id.write({'invoice_date_due': invoice_date})

        # Post the invoice and return
        invoice_id.action_post()
        return invoice_id

    def _create_payment(self):
        # Flag normal (cash/card) payments as deposit-collection when the order
        # has deposit_paid lines, so that loyalty is NOT earned on those payments.
        # Loyalty will be earned instead when the deposit is applied on a future order.
        has_deposit_line = any(
            l.am_line_type == 'deposit_paid' for l in self.sale_id.order_line
        )
        voucher_journal = self.sale_id.company_id.payment_voucher_journal_id
        payment_ids = self.env['account.payment']
        for line in self.line_ids:
            if voucher_journal and line.journal_id == voucher_journal:
                ref = f"Voucher Number: {line.ref or ''}"
            else:
                ref = f"Approval: {line.ref or ''} | Last Digits: {line.last_digit or ''}"
            vals = {
                'payment_type': 'inbound',
                'partner_id': self.partner_id.id,
                'amount': line.amount,
                'currency_id': self.currency_id.id,
                'journal_id': line.journal_id.id,
                'ref': ref,
                'non_commissionable': line.non_commissionable,
                'am_source': line.am_source,
                'is_deposit_collection': has_deposit_line and line.am_source == 'normal',
            }
            payment_id = self.env['account.payment'].create(vals)

            _logger.info(f'Payment created: {payment_id}')

            payment_id.action_post()
            payment_ids |= payment_id
        return payment_ids

    @api.model
    def _get_line_to_reconcile(self, invoice_id, payment_ids):
        domain = [
            ('parent_state', '=', 'posted'),
            ('account_type', 'in', ('asset_receivable', 'liability_payable')),
            ('reconciled', '=', False),
        ]
        payment_lines = payment_ids.line_ids.filtered_domain(domain)
        lines = invoice_id.line_ids
        return payment_lines + lines

    @api.model
    def reconcile(self, line_ids):
        """
        Reconcile the journal items
        """
        for account in line_ids.account_id:
            if account.account_type not in ('asset_receivable', 'liability_payable'):
                continue
            line_ids \
                .filtered_domain([('account_id', '=', account.id), ('reconciled', '=', False)]) \
                .reconcile()

    def action_cancel(self):
        self.ensure_one()
        if self.sale_id.package_simulator_ids:
            self.sale_id.action_reverse_conversion()
        return {'type': 'ir.actions.act_window_close'}


class WizSalePaymentLine(models.TransientModel):
    _name = 'wiz.sale.payment.line'
    _description = 'Payment lines for Payment Register Wizard'

    wiz_id = fields.Many2one('wiz.sale.payment', 'Wizard', ondelete='cascade')
    journal_category_id = fields.Many2one('journal.payment.category', 'Payment Category')
    company_id = fields.Many2one(related='wiz_id.sale_id.company_id', string='Company')
    journal_id = fields.Many2one('account.journal', 'Payment Method', domain="[('type', 'in', ['cash', 'bank']), ('company_id', '=', company_id)]")
    currency_id = fields.Many2one(related='wiz_id.currency_id', string='Currency')
    amount = fields.Monetary('Amount')
    ref = fields.Char('Approval Code')
    last_digit = fields.Char('Card 4 Digits')
    ref_required = fields.Boolean('Approval Code Required', compute='_compute_ref_required')
    non_commissionable = fields.Boolean('Non-Commissionable', default=False)
    is_applied_deposit_line = fields.Boolean(
        string='From Applied Customer Deposit',
        default=False,
        help='Set when this line represents applied customer deposit on the order; not removable from the payment wizard.',
    )
    am_source = fields.Selection(
        [('normal', 'Normal'), ('deposit', 'Deposit'), ('package_conversion', 'Package Conversion')],
        string='Source of fund',
        default='normal',
    )

    @api.depends('journal_id')
    def _compute_ref_required(self):
        for line in self:
            line.ref_required = line.journal_id.is_installment
