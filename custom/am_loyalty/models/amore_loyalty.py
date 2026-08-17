from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class AmoreLoyalty(models.Model):
    _name = 'amore.loyalty'
    _description = 'Amore Loyalty Program'
    _rec_name = 'partner_id'

    partner_id = fields.Many2one('res.partner', string='Customer', required=True)
    date = fields.Date('Date', required=True)
    expiry_date = fields.Date('Expiry Date')
    point = fields.Integer('Points (Original)')
    balance = fields.Integer('Balance')
    available = fields.Integer('Available Points', help="not expired, and unreserved", compute='_compute_available_point')
    payment_id = fields.Many2one('account.payment', string='Payment')
    note = fields.Text('Note')
    reset_point = fields.Boolean('Reset Points', default=True)
    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('expired', 'Expired'), ('cancelled', 'Cancelled')], default='draft')

    def show_order(self):
        self.ensure_one()
        if not self.payment_id:
            return False

        # loyalty → payment → reconciled invoice(s) → sale.order
        payment_move = self.sudo().payment_id.move_id
        invoices = self.env['account.move'].sudo()
        for line in payment_move.line_ids:
            for partial in line.matched_debit_ids | line.matched_credit_ids:
                counterpart_line = (
                    partial.debit_move_id
                    if partial.credit_move_id == line
                    else partial.credit_move_id
                )
                inv = counterpart_line.move_id
                if inv.move_type in ('out_invoice', 'out_refund'):
                    invoices |= inv

        sale_orders = invoices.mapped('invoice_line_ids.sale_line_ids.order_id')

        if not sale_orders:
            return False

        action = {
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
        }
        if len(sale_orders) == 1:
            action.update({
                'name': 'Sale Order',
                'view_mode': 'form',
                'res_id': sale_orders.id,
            })
        else:
            action.update({
                'name': 'Sale Orders',
                'view_mode': 'tree,form',
                'domain': [('id', 'in', sale_orders.ids)],
            })
        return action

    def _compute_available_point(self):
        today = fields.Date.today()
        for rec in self:
            if rec.expiry_date < today:
                rec.available = 0
            else:
                domain = [('loyalty_id', '=', rec.id)]
                usage_ids = self.env['sale.line.loyalty'].sudo().search(domain)
                quotation_usage_ids = usage_ids.filtered(lambda r: r.sale_line_id.state in ['draft', 'sent'])
                reserved_lst = quotation_usage_ids.mapped('point_used')
                rec.available = reserved_lst and (rec.balance - sum(reserved_lst)) or rec.balance
