# -*- coding: utf-8 -*-
import logging

from odoo import models, fields, api, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class WizPrintReceiptLine(models.TransientModel):
    _name = 'wiz.print.receipt.line'
    _description = 'Print Receipt Line'

    wizard_id = fields.Many2one('wiz.print.receipt', required=True, ondelete='cascade')
    # Store as Integer to avoid account.move record-rule check when reading the field
    invoice_res_id = fields.Integer('Invoice ID', required=True)
    name = fields.Char('Invoice', readonly=True)
    invoice_date = fields.Date('Date', readonly=True)
    amount_total = fields.Monetary('Total', readonly=True, currency_field='currency_id')
    amount_residual = fields.Monetary('Balance Due', readonly=True, currency_field='currency_id')
    payment_state = fields.Selection([
        ('not_paid', 'Not Paid'),
        ('in_payment', 'In Payment'),
        ('paid', 'Paid'),
        ('partial', 'Partial'),
        ('reversed', 'Reversed'),
        ('invoicing_legacy', 'Invoicing App Legacy'),
    ], string='Payment Status', readonly=True)
    currency_id = fields.Many2one('res.currency', 'Currency', readonly=True)
    partner_email = fields.Char(related='wizard_id.sale_order_id.partner_id.email', string='Member Email', readonly=True)

    def action_print(self):
        self.ensure_one()
        # sudo() bypasses the account.move company record rule
        invoice = self.env['account.move'].sudo().browse(self.invoice_res_id)
        # Build allowed_company_ids to include the invoice's company
        current_allowed = list(self.env.context.get('allowed_company_ids', self.env.companies.ids))
        if invoice.company_id.id not in current_allowed:
            current_allowed = current_allowed + [invoice.company_id.id]
        cids = ','.join(str(c) for c in current_allowed)
        return {
            'type': 'ir.actions.act_url',
            'url': f'/report/pdf/amore_print.report_sale_receipt/{self.invoice_res_id}?cids={cids}',
            'target': 'new',
        }

    def action_email(self):
        self.ensure_one()
        partner = self.wizard_id.sale_order_id.partner_id
        if not partner.email:
            raise UserError(_(
                'The customer "%s" does not have an email address.'
            ) % partner.name)
        invoice = self.env['account.move'].sudo().browse(self.invoice_res_id)
        if not invoice.company_id.email:
            _logger.info(
                'Skipping manual sale receipt email for invoice %s because company %s has no email configured.',
                invoice.name,
                invoice.company_id.display_name,
            )
            return {'type': 'ir.actions.act_window_close'}
        template = self.env.ref('amore_print.mail_template_sale_payment_receipt', raise_if_not_found=False)
        if not template:
            raise UserError(_('Receipt email template not found. Please contact your administrator.'))
        template.send_mail(invoice.id, force_send=True)
        return {'type': 'ir.actions.act_window_close'}


class WizPrintReceipt(models.TransientModel):
    _name = 'wiz.print.receipt'
    _description = 'Print Receipt'

    sale_order_id = fields.Many2one('sale.order', string='Sale Order', required=True, readonly=True)
    partner_email = fields.Char(related='sale_order_id.partner_id.email', string='Member Email', readonly=True)
    line_ids = fields.One2many('wiz.print.receipt.line', 'wizard_id', string='Invoices', readonly=True)
