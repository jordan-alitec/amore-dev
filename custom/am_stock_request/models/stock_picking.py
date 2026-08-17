from odoo import fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    request_id = fields.Many2one(
        'stock.request', string='Stock Request',
        copy=False, index=True,
        help='Stock request that originated this transfer')

    send_id = fields.Many2one(
        'stock.send', string='Stock Send',
        copy=False, index=True,
        help='Stock send that originated this transfer')

