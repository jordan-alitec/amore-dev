from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class ResPartner(models.Model):
    _inherit = 'res.partner'

    unpaid_invoice_count = fields.Integer('Unpaid Invoices Count', compute='_compute_unpaid_invoice_count')
    deposit_count = fields.Integer('Deposit Count', compute='_compute_deposit_count')

    def _compute_deposit_count(self):
        for rec in self:
            rec.deposit_count = self.env['amore.customer.deposit'].search_count([
                ('partner_id', '=', rec.id),
                ('state', '=', 'new')
            ])

    def show_deposit(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Deposits',
            'view_mode': 'tree,form',
            'res_model': 'amore.customer.deposit',
            'domain': [('partner_id', '=', self.id)],
            'context': {
                'default_partner_id': self.id,
                'create': False,
                'edit': False,
                'delete': False,
            }
        }

    def _compute_unpaid_invoice_count(self):
        for rec in self:
            domain = [('partner_id', '=', rec.id),
                      ('state', '=', 'posted'),
                      ('move_type', '=', 'out_invoice'),
                      ('payment_state', 'in', ['not_paid', 'partial'])]
            rec.unpaid_invoice_count = self.env['account.move'].sudo().search_count(domain)


    def action_list_unpaid_invoice(self):
        self.ensure_one()
        unpaid_data = self.get_all_unpaid_invoice()
        vals = {'partner_id': self.id,
                'line_ids': [(0, 0, {
                    'invoice_name': data['invoice_name'],
                    'invoice_date': data['invoice_date'],
                    'company_name': data['company_name'],
                    'unpaid_amount': data['unpaid_amount'],
                    'division':data['division']
                }) for data in unpaid_data]}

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

    def get_all_unpaid_invoice(self):
        """
        Return unpaid IHP invoices grouped by sale order.
        For each IHP sale order, only the earliest unpaid invoice (by invoice_date)
        is returned — i.e. the next instalment due.
        """
        self.ensure_one()
        domain = [
            ('partner_id', '=', self.id),
            ('state', '=', 'posted'),
            ('move_type', '=', 'out_invoice'),
            ('payment_state', 'in', ['not_paid', 'partial']),
        ]
        invoice_ids = self.env['account.move'].sudo().search(domain)

        # Separate IHP and non-IHP invoices
        so_invoice_map = {}   # {sale.order (IHP): [account.move, ...]}
        ihp_invoice_ids = self.env['account.move']
        non_ihp_invoices = []

        for invoice in invoice_ids:
            ihp_orders = invoice.invoice_line_ids.sale_line_ids.order_id.filtered(
                lambda o: o.ihp_id
            )
            if ihp_orders:
                ihp_invoice_ids |= invoice
                for so in ihp_orders:
                    so_invoice_map.setdefault(so, []).append(invoice)
            else:
                non_ihp_invoices.append(invoice)

        invoices_to_show = []

        # IHP: one line per sale order (earliest unpaid instalment only)
        for so, invoices in so_invoice_map.items():
            next_invoice = min(
                invoices,
                key=lambda inv: inv.invoice_date or inv.create_date.date()
            )
            invoices_to_show.append(next_invoice)

        # Non-IHP: all unpaid invoices
        invoices_to_show.extend(non_ihp_invoices)

        res = []
        for invoice in invoices_to_show:
            division = ""
            for line in invoice.invoice_line_ids:
                if line.product_id.division:
                    if line.product_id.division == 'wellness':
                        line_division = "Wellness"
                    elif line.product_id.division == 'fitness':
                        line_division = "Fitness"
                    else:
                        line_division = "Personal Trainer"
                    division = division + ', ' + line_division
            res.append({
                'invoice_name': invoice.name,
                'invoice_date': invoice.invoice_date,
                'company_name': invoice.company_id.name,
                'unpaid_amount': invoice.amount_residual,
                'division': division.strip(','),
            })
        return res
