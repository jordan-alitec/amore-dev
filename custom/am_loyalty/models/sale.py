from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    loyalty_point = fields.Integer('Loyalty Point', compute='_compute_loyalty_point')
    expiring_loyalty_point = fields.Integer('Expiring Loyalty Point', compute='_compute_loyalty_point')

    @api.depends('partner_id')
    def _compute_loyalty_point(self):
        for rec in self:
            rec.loyalty_point = rec.partner_id.loyalty_point
            rec.expiring_loyalty_point = rec.partner_id.loyalty_expiring

    product_redeem_points = fields.Integer('Redeemed Points (Physical Products)', compute='_compute_product_redeem_points')

    @api.depends('order_line.product_id', 'order_line.am_line_type')
    def _compute_product_redeem_points(self):
        for rec in self:
            redeemed_points = 0
            # Filter for lines that are physical products (consu or product) and are loyalty redemptions
            # We need to find the loyalty usage associated with these lines.
            # The structure is: SaleOrder -> SaleOrderLine -> SaleLineLoyalty
            
            # 1. Identify relevant lines
            relevant_lines = rec.order_line.filtered(lambda l: l.am_line_type == 'loyalty_redemption' and l.product_id.detailed_type in ['consu', 'product'])
            
            # 2. Sum the points used from the related sale.line.loyalty records
            # We can use a search or mapped. Assuming sale.line.loyalty has a Many2one to sale.order.line
            
            # Since there isn't a direct One2many from SaleLine to SaleLineLoyalty in the file I viewed (it has _name='sale.line.loyalty' and sale_line_id Many2one),
            # we should check if there is a relation or search.
            # Looking at `SaleLineLoyalty` definition in line 163:
            # sale_line_id = fields.Many2one('sale.order.line', 'sale line', ondelete='cascade')
            # There is NO One2many inverse on sale.order.line in the file I saw.
            # So I have to do a search.
            
            if relevant_lines:
                 domain = [('sale_line_id', 'in', relevant_lines.ids)]
                 loyalty_usages = self.env['sale.line.loyalty'].search(domain)
                 redeemed_points = sum(loyalty_usages.mapped('point_used'))
            
            rec.product_redeem_points = redeemed_points

    def _prepare_wiz_sale_package_vals(self):
        """
        Extend the method, to add the loyalty balance
        """
        vals = super(SaleOrder, self)._prepare_wiz_sale_package_vals()
        vals['loyalty_expiring'] = self.partner_id.loyalty_expiring
        vals['loyalty_balance'] = self.partner_id.loyalty_point
        vals['loyalty_reserved'] = self.partner_id.reserved_loyalty_point
        return vals

    def action_use_loyalty(self):
        self.ensure_one()
        vals = {
            'sale_id': self.id,
            'partner_id': self.partner_id.id,
        }
        wiz_id = self.env['wiz.use.loyalty'].create(vals)
        line_lst = wiz_id._prepare_loyalty_lines_vals()
        wiz_id.line_ids = line_lst

        action = {
            'type': 'ir.actions.act_window',
            'name': 'Select Loyalty Points to use',
            'view_mode': 'form',
            'res_model': 'wiz.use.loyalty',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id
        }
        return action

    def action_confirm(self):
        sale_line_ids = self.order_line
        loyalty_ids = self.env['sale.line.loyalty'].search([('sale_line_id', 'in', sale_line_ids.ids)])
        loyalty_ids.apply()
        return super(SaleOrder, self).action_confirm()

    def action_cancel(self):
        confirmed_order_ids = self.filtered(lambda r: r.state in ['sale', 'done'])
        line_ids = confirmed_order_ids.order_line
        loyalty_ids = self.env['sale.line.loyalty'].search([('sale_line_id', 'in', line_ids.ids)])
        loyalty_ids.cancel()
        return super(SaleOrder, self).action_cancel()


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    am_line_type = fields.Selection(selection_add=[('loyalty_redemption', 'Loyalty Redemption')])


    @api.onchange('product_uom_qty', 'price_unit')
    def prevent_change_loyalty(self):
        loyalty_product_str = self.env['ir.config_parameter'].sudo().get_param('sale.loyalty_use_id')
        loyalty_product = int(loyalty_product_str)
        if self.product_id.id == loyalty_product:
            raise UserError('You cannot manually change the values for loyalty line')

    def button_qty_add(self):
        self.ensure_one()
        if self.am_line_type == 'loyalty_redemption':
            return
        super(SaleOrderLine, self).button_qty_add()

    def button_qty_deduct(self):
        self.ensure_one()
        if self.am_line_type == 'loyalty_redemption':
            return
        super(SaleOrderLine, self).button_qty_deduct()


class SaleLineLoyalty(models.Model):
    _name = 'sale.line.loyalty'
    _description = 'Usage of loyalty points'

    sale_line_id = fields.Many2one('sale.order.line', 'sale line', ondelete='cascade')
    loyalty_id = fields.Many2one('amore.loyalty', 'Loyalty Record', ondelete='restrict')
    loyalty = fields.Integer(related='loyalty_id.id', string='Loyalty ID', readonly=True)
    point_used = fields.Integer(string='Point used')

    def unlink(self):
        cannot_delete_ids =  self.filtered(lambda r: r.sale_line_id.state in ['sale', 'done'])
        if len(cannot_delete_ids) > 0:
            order_list = cannot_delete_ids.mapped('order_id.name')
            msg = ", ".join(order_list)
            raise UserError('Loyalty usage can be deleted only of the order status is in draft %s' % msg)
        return super(SaleLineLoyalty, self).unlink()

    def cancel(self):
        for rec in self:
            rec.loyalty_id.balance += rec.point_used

    def apply(self):
        for rec in self:
            if rec.loyalty_id.balance < rec.point_used:
                raise UserError('Insufficient Remaining Points for loyalty record: %s' % rec.loyalty_id.id)
            rec.loyalty_id.balance -= rec.point_used