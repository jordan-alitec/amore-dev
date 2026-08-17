from odoo import api, fields, models, _
from odoo.exceptions import UserError


class StockSendLine(models.Model):
    _name = 'stock.send.line'
    _description = 'Stock Send Line'
    _order = 'sequence, id'

    sequence = fields.Integer('Sequence', default=10)
    send_id = fields.Many2one(
        'stock.send', string='Send', required=True, ondelete='cascade')

    product_id = fields.Many2one(
        'product.product', string='Product', required=True,
        domain=[('type', 'in', ['product', 'consu'])])
    product_uom_id = fields.Many2one(
        'uom.uom', string='Unit of Measure',
        compute='_compute_product_uom', store=True, readonly=False)

    qty_send = fields.Float('Qty to Send', required=True, default=1.0)
    notes = fields.Char('Notes')

    delivery_stock_move = fields.Integer('Delivery Stock Move ID', copy=False)
    receive_stock_move = fields.Integer('Receive Stock Move ID', copy=False)

    @api.depends('product_id')
    def _compute_product_uom(self):
        for line in self:
            line.product_uom_id = line.product_id.uom_id

    @api.ondelete(at_uninstall=False)
    def _unlink_except_non_draft(self):
        if any(line.send_id.state != 'draft' for line in self):
            raise UserError(_('You cannot delete a stock send line once the send has been dispatched.'))
