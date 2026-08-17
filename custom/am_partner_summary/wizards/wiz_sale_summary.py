from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizSaleSummary(models.TransientModel):
    _name = 'wiz.sale.summary'
    _description = 'Sale Summary Wizard'

    partner_id = fields.Many2one('res.partner', string='Partner')
    sale = fields.Integer('Sale ID')
    company = fields.Integer('Company ID')
    company_name = fields.Char('Branch Name', readonly=True)
    sale_date = fields.Datetime('Purchase Date', readonly=True)
    sale_name = fields.Char('Receipt Number', readonly=True)
    division = fields.Selection([
        ('wellness', 'Wellness'),
        ('fitness', 'Fitness'),
        ('pt', 'Personal Trainer'),
    ], string='Division', readonly=True)
    untaxed_amount = fields.Float('Amount', readonly=True)
    tax_amount = fields.Float('GST', readonly=True)
    taxed_amount = fields.Float('Total', readonly=True)
    tendered_amount = fields.Float('To Tender', readonly=True, help='Net of any package conversion')
    outstanding_amount = fields.Float('Outstanding', readonly=True)
    state = fields.Selection(selection=[
            ('draft', "Quotation"),
            ('sent', "Quotation Sent"),
            ('sale', "Sales Order"),
            ('done', "Locked"),
            ('cancel', "Cancelled"),],
        string="Status", readonly=True, default='draft')

    def action_preview_sale_order(self):
        self.ensure_one()
        sale_id = self.env['sale.order'].sudo().browse(self.sale).exists()
        if sale_id:
            action = self.env.ref('am_partner_summary.action_sale_order_pos_form_custom').read()[0]
            action['res_id'] = sale_id.id
            action['context'] = dict(self.env.context, default_partner_id=sale_id.partner_id.id)
            return action

    def button_unpaid_invoice(self):
        self.ensure_one()
        sale_id = self.env['sale.order'].sudo().browse(self.sale)
        invoice_ids = sale_id.invoice_ids.filtered(lambda x: x.state == 'posted' and x.move_type == 'out_invoice' and x.payment_state in ['not_paid', 'partial'])
        invoice_ids = invoice_ids.sorted(key=lambda x: x.invoice_date)

        vals = {'partner_id': self.partner_id.id,
                'line_ids': [(0, 0, {
                    'invoice_name': invoice.name,
                    'invoice_date': invoice.invoice_date,
                    'company_name': invoice.company_id.name,
                    'unpaid_amount': invoice.amount_residual,
                }) for invoice in invoice_ids]}

        wiz_id = self.env['wiz.unpaid.invoice'].create(vals)
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Invoice to pay',
            'view_mode': 'form',
            'res_model': 'wiz.unpaid.invoice',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id
        }
        return action
