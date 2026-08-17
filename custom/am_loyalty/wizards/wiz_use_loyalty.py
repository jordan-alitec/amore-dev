from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizUseLoyalty(models.TransientModel):
    _name = 'wiz.use.loyalty'
    _description = 'Wizard Select Loyalty Point'

    sale_id = fields.Many2one('sale.order', 'Sales Order')
    partner_id = fields.Many2one('res.partner', 'Customer')
    loyalty_point = fields.Integer(string='Loyalty Point', compute='_compute_loyalty_point')
    loyalty_expiring = fields.Integer(related='partner_id.loyalty_expiring', string='Expiring Loyalty Point', readonly=1)

    point_to_redeem = fields.Integer('Point to Redeem')
    line_ids = fields.One2many('wiz.use.loyalty.line', 'wiz_id', 'Loyalty Lines')

    @api.depends('partner_id')
    def _compute_loyalty_point(self):
        for rec in self:
            rec.loyalty_point = rec.partner_id.loyalty_point - rec.partner_id.reserved_loyalty_point

    def _prepare_loyalty_lines_vals(self):
        """
        Return dict for the loyalty lines for the partner. This method is supposed to be called by the model that
        is creating the wizard. It is not intended to be used by the self
        """
        domain = [('partner_id', '=', self.partner_id.id), ('state', '=', 'active')]
        loyalty_ids = self.env['amore.loyalty'].search(domain)

        # loyalty_id.available already deducts points reserved in draft/sent orders,
        # so no further subtraction is needed here.
        line_lst = []
        for loyalty_id in loyalty_ids:
            available = loyalty_id.available
            if available > 0:
                line_lst.append((0, 0, {
                    'loyalty_id': loyalty_id.id,
                    'available_point': available,
                }))
        return line_lst

    def action_confirm(self):
        if self.point_to_redeem == 0:
            # Not points to redeem == Cancel
            return

        self.assign_point()

        total_assigned = sum(self.line_ids.mapped('assigned'))
        if total_assigned < self.point_to_redeem:
            raise UserError(
                f'Insufficient loyalty points: {total_assigned} available, {self.point_to_redeem} requested.'
            )

        sale_line_id = self._consume_point()
        self._link_loyalty_sale_line(sale_line_id)
        return sale_line_id

    def assign_point(self):
        self.ensure_one()
        sorted_line_ids = self.line_ids.sorted(key=lambda r: r.date)
        remaining = self.point_to_redeem
        for line in sorted_line_ids:
            if remaining == 0:
                break
            if line.available_point >= remaining:
                line.assigned = remaining
                remaining = 0
            else:
                line.assigned = line.available_point
                remaining -= line.available_point

    def _consume_point(self):

        # Add a sale order line with the loyalty usage
        loyalty_product_str = self.env['ir.config_parameter'].sudo().get_param('sale.loyalty_use_id')
        loyalty_product = int(loyalty_product_str)
        if not loyalty_product:
            raise UserError('No catalog item defined for Loyalty Points. please check the configuration')

        loyalty_product_id = self.env['product.product'].browse(loyalty_product)

        conversion_rate = int(self.env['ir.config_parameter'].sudo().get_param('sale.loyalty_conversion_rate'))
        if not conversion_rate:
            raise UserError('Conversion rate is not defined for Loyalty Point. Please check the configuration')

        seq = self.sale_id._get_next_seq()
        section_vals = {
            'order_id': self.sale_id.id,
            'display_type': 'line_section',
            'name': 'Loyalty Redemption',
            'sequence': seq,
        }
        loyalty_section = self.env['sale.order.line'].create(section_vals)

        vals = {
            'sequence': seq + 1,
            'product_id': loyalty_product,
            'name': f'{loyalty_product_id.name}: {self.point_to_redeem} points',
            'product_uom_qty': 1,
            'price_unit': -self.point_to_redeem / conversion_rate,
            'am_line_type': 'loyalty_redemption',
            'order_id': self.sale_id.id}

        sale_line_id = self.env['sale.order.line'].create(vals)
        return sale_line_id

    def _link_loyalty_sale_line(self, sale_line_id):
        # Add the link between the sale order line and loyalty usage
        for line in self.line_ids.filtered(lambda r: r.assigned > 0):
            usage_vals = {'sale_line_id': sale_line_id.id,
                          'loyalty_id': line.loyalty_id.id,
                          'point_used': line.assigned}
            self.env['sale.line.loyalty'].create(usage_vals)


class WizUseLoyaltyLine(models.TransientModel):
    _name = 'wiz.use.loyalty.line'
    _description = 'Wizard Select Loyalty Lines'

    wiz_id = fields.Many2one('wiz.use.loyalty')
    loyalty_id = fields.Many2one('amore.loyalty', 'Loyalty Record')
    date = fields.Date(related='loyalty_id.date', string='Date', readonly=1)
    available_point = fields.Integer(string='Available Points', readonly=1)
    assigned = fields.Integer('To use')

    # @api.onchange('assigned')
    # def onchange_assigned(self):
    #     if self.assigned > self.available_point:
    #         self.assigned = 0


