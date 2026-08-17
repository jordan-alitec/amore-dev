from odoo import fields, models
from odoo.exceptions import UserError


class WizAddAdminFee(models.TransientModel):
    _name = 'wiz.add.admin.fee'
    _description = 'Add Admin Fee'

    sale_id = fields.Many2one('sale.order', 'Sale Order', required=True)
    description = fields.Char('Description', default='Admin fee', required=True)
    amount = fields.Char('Amount')

    def _get_admin_fee_product(self):
        product_id_str = self.env['ir.config_parameter'].sudo().get_param('misc.admin.fee')
        product = self.env['product.product'].browse(int(product_id_str))
        if not product.exists():
            raise UserError('No Admin fee Configured, please contact the administrator')
        return product

    def action_confirm(self):
        self.ensure_one()
        try:
            price_unit = float(self.amount) if self.amount else 0.0
        except (ValueError, TypeError):
            raise UserError(f'Invalid amount: "{self.amount}". Please enter a numeric value.')

        product = self._get_admin_fee_product()
        sequence = self.sale_id._get_next_seq()
        self.env['sale.order.line'].create({
            'order_id': self.sale_id.id,
            'sequence': sequence,
            'product_id': product.id,
            'name': self.description,
            'price_unit': price_unit,
            'product_uom_qty': 1,
            'line_locked': True,
        })
        return {'type': 'ir.actions.act_window_close'}
