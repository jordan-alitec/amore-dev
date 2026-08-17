from odoo import api, fields, models
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class SaleFilteredProduct(models.Model):
    _name = 'sale.filtered.product'
    _description = 'Filtered Package'

    sale_id = fields.Many2one('sale.order', 'Sale Order', ondelete='cascade')
    product_id = fields.Many2one('product.product', 'Service Package')
    usage_branch_ids = fields.Many2many('res.company', string='Usage Branch')
    branch_required = fields.Boolean('Branch Required', compute='_compute_branch_required')
    branch_domain = fields.Binary('Branch Domain', compute='_compute_branch_required')

    @api.depends('product_id')
    def _compute_branch_required(self):
        for rec in self:
            product_id = rec.product_id
            rec.branch_required = product_id and product_id.division == 'fitness' and product_id.am_type == 'service' and product_id.use_company_ids
            if rec.branch_required:
                rec.branch_domain = [('id', 'in', rec.product_id.use_company_ids.ids)]
            else:
                rec.branch_domain = [(1, '=', 1)]

    default_code = fields.Char('Code')
    name = fields.Char('Name')
    price = fields.Float('Price', readonly=True)
    available_qty = fields.Float('Available Qty', compute='_compute_available_qty')
    qty = fields.Integer('Qty')

    @api.depends('product_id')
    def _compute_available_qty(self):
        for rec in self:
            rec.available_qty = rec.product_id.virtual_available if rec.product_id else 0.0

    def add_product(self):
        self.ensure_one()
        if self.product_id.detailed_type == 'product' and self.available_qty < self.qty:
            raise UserError(f'Insufficient stock for "{self.product_id.name}": available {self.available_qty}, requested {self.qty}.')

        if self.branch_required and not self.usage_branch_ids:
            wizard = self.env['wiz.sale.branch.select'].create({'filtered_product_id': self.id})
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'wiz.sale.branch.select',
                'res_id': wizard.id,
                'view_mode': 'form',
                'target': 'new',
            }

        if len(self.usage_branch_ids) > self.product_id.branch_max_select:
            raise UserError(f'You can select maximum {self.product_id.branch_max_select} branches for this product.')

        vals = self._prepare_vals_add_product()
        self.env['sale.order.line'].create(vals)

    def _prepare_vals_add_product(self):
        sale_order = self.sale_id
        sequence = sale_order._get_next_seq()
        usage_branch = self.usage_branch_ids and [(4, br_id.id, 0) for br_id in self.usage_branch_ids] or False
        price = self.price
        name = len(self.usage_branch_ids) > 0 and f'{self.product_id.name}\n(Club(s): {", ".join(self.usage_branch_ids.mapped("name"))})' or self.product_id.name
        vals = {
            'order_id': sale_order.id,
            'sequence': sequence,
            'product_id': self.product_id.id,
            'product_uom_qty': self.qty,
            'name': name,
            'price_unit': price,
            'usage_branch_ids': usage_branch,
        }
        return vals
