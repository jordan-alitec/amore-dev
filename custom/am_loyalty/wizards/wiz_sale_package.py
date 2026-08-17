from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizardSalePackage(models.TransientModel):
    _inherit = 'wiz.sale.package'

    loyalty_balance = fields.Integer('Loyalty Points Balance', readonly=True)
    loyalty_expiring = fields.Integer('Expiring Loyalty Points', readonly=True)
    loyalty_reserved = fields.Integer('Loyalty Reserved', readonly=True)

class WizFilteredProduct(models.TransientModel):
    _inherit = 'wiz.filtered.product'

    loyalty_point = fields.Integer(related='product_id.loyalty_point', string='Loyalty Point', store=True)
    show_redeem = fields.Boolean('Show Redeem', compute='_compute_redeem')

    @api.depends('qty')
    def _compute_redeem(self):
        for rec in self:
            # Check if partner has enough points
            has_enough_points = (rec.wiz_id.loyalty_balance - rec.wiz_id.loyalty_reserved) >= (rec.loyalty_point * rec.qty)
            
            # Check if order limit is exceeded
            # STRICT: If limit is 0, redemption is not allowed (unless item is 0 points)
            max_redeem_point = int(self.env['ir.config_parameter'].sudo().get_param('sale.loyalty_product_max_redeem_point') or 0)
            
            current_usage = rec.wiz_id.sale_id.product_redeem_points
            within_limit = (current_usage + (rec.loyalty_point * rec.qty)) <= max_redeem_point

            rec.show_redeem = rec.loyalty_point and has_enough_points and within_limit or False

    def button_redeem(self):
        self.ensure_one()
        sale_line_id = self._redeem_product()
        self._link_loyalty_sale_line(sale_line_id)

    def _redeem_product(self):
        name = self.product_id.name + "\n(Loyalty Reward)"
        sale_id = self.wiz_id.sale_id
        vals = {'product_id': self.product_id.id,
                'name': name,
                'am_line_type': 'loyalty_redemption',
                'product_uom_qty': self.qty,
                'price_unit': 0,
                'order_id': sale_id.id}

        sale_line_id = self.env['sale.order.line'].create(vals)
        return sale_line_id

    def _link_loyalty_sale_line(self, sale_line_id):
        """
        Add the link between the sale order line and loyalty usage
        """
        sale_id = self.wiz_id.sale_id
        partner_id = sale_id.partner_id
        loyalty_point = self.loyalty_point * self.qty
        res = partner_id._consume_loyalty(loyalty_point)
        if not res:
            raise UserError('Unable to redeem point. Is there sufficient available points?')

        for item in res:
            usage_vals = {'loyalty_id': item[0],
                          'sale_line_id': sale_line_id.id,
                          'point_used': item[1]}
            self.env['sale.line.loyalty'].create(usage_vals)
