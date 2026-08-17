from odoo import models, fields, api
from odoo.exceptions import UserError

class SaleOrder(models.Model):
    _inherit = 'sale.order'

    can_delete = fields.Boolean('Can Delete', compute='_compute_can_delete', store=False)

    posted_invoice_count = fields.Integer(
        'Posted Invoice Count',
        compute='_compute_posted_invoice_count',
    )

    @api.depends('invoice_ids.state')
    def _compute_posted_invoice_count(self):
        for order in self:
            order.posted_invoice_count = len(order.sudo().invoice_ids.filtered(
                lambda inv: inv.state == 'posted'
            ))

    def button_print_receipt(self):
        self.ensure_one()
        invoices = self.sudo().invoice_ids.filtered(lambda inv: inv.state == 'posted')
        line_vals = []
        for inv in invoices:
            line_vals.append((0, 0, {
                'invoice_res_id': inv.id,
                'name': inv.name,
                'invoice_date': inv.invoice_date,
                'amount_total': inv.amount_total,
                'amount_residual': inv.amount_residual,
                'payment_state': inv.payment_state,
                'currency_id': inv.currency_id.id,
            }))
        wiz = self.env['wiz.print.receipt'].create({
            'sale_order_id': self.id,
            'line_ids': line_vals,
        })
        return {
            'type': 'ir.actions.act_window',
            'name': 'Print Receipt',
            'res_model': 'wiz.print.receipt',
            'res_id': wiz.id,
            'view_mode': 'form',
            'target': 'new',
        }

    @api.depends('state', 'invoice_count', 'delivery_count',
                 'service_package_count', 'credit_package_count', 'combo_package_count')
    def _compute_can_delete(self):
        for order in self:
            if order.state == 'cancel':
                conversion_count = self.env['package.conversion'].search_count([
                    ('sale_id', '=', order.id), ('state', '!=', 'cancel')
                ])
                order.can_delete = (
                    order.invoice_count == 0 and
                    order.delivery_count == 0 and
                    order.service_package_count == 0 and
                    order.credit_package_count == 0 and
                    order.combo_package_count == 0 and
                    conversion_count == 0
                )
            else:
                order.can_delete = False

    def action_open_pos_form(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(self.env.ref('am_sale_ui.view_sale_order_pos_form').id, 'form')],
            'target': 'current',
        }

    def action_delete_order(self):
        self.ensure_one()
        if not self.can_delete:
            raise UserError('This order cannot be deleted.')
        action = self.env.ref('am_sale_ui.action_sale_order_pos_ui').sudo().read()[0]
        self.unlink()
        return action

    pos_panel_section = fields.Selection([
        ('products', 'Products'),
        ('payment', 'Payment'),
        ('locker', 'Locker'),
        ('conversion', 'Conversion'),
    ], string='POS Panel Section', default='products',
       help='Technical field to control which panel is shown in the POS form')

    has_deposit_line = fields.Boolean(
        compute='_compute_has_deposit_line',
        store=False
    )

    @api.depends('line_no_downpayment_ids.product_id')
    def _compute_has_deposit_line(self):
        for order in self:
            order.has_deposit_line = any(
                line.product_id.default_code == 'DEPOSIT'
                for line in order.line_no_downpayment_ids
            )

class AccountMove(models.Model):
    _inherit = 'account.move'

    def action_view_source_sale_orders(self):
        result = super().action_view_source_sale_orders()
        form_view_id = self.env.ref('am_sale_ui.view_sale_order_pos_form', raise_if_not_found=False)
        if form_view_id and result.get('views'):
            result['views'] = [(form_view_id.id, 'form')]
        return result
