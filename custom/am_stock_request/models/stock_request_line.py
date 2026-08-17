from odoo import api, fields, models, _
from odoo.exceptions import UserError


class StockRequestLine(models.Model):
    _name = 'stock.request.line'
    _description = 'Stock Request Line'
    _order = 'sequence, id'

    sequence = fields.Integer('Sequence', default=10)
    request_id = fields.Many2one(
        'stock.request', string='Request', required=True, ondelete='cascade')

    product_id = fields.Many2one(
        'product.product', string='Product', required=True,
        domain=[('type', 'in', ['product', 'consu'])])
    product_uom_id = fields.Many2one(
        'uom.uom', string='Unit of Measure',
        compute='_compute_product_uom', store=True, readonly=False)

    qty_requested = fields.Float('Requested Qty', required=True, default=1.0)
    qty_transferred = fields.Float('Transferred Qty', default=0.0)
    notes = fields.Char('Notes')

    delivery_stock_move = fields.Integer('Delivery Stock Move ID', copy=False)
    receive_stock_move = fields.Integer('Receive Stock Move ID', copy=False)

    @api.depends('product_id')
    def _compute_product_uom(self):
        for line in self:
            line.product_uom_id = line.product_id.uom_id

    @api.ondelete(at_uninstall=False)
    def _unlink_except_non_draft(self):
        if any(line.request_id.state != 'draft' for line in self):
            raise UserError(_('You cannot delete a stock request line once the request has been submitted.'))
