from odoo import models, fields

class StockMove(models.Model):
	_inherit = 'stock.move'

	soc_origin = fields.Char(related="picking_id.origin", string="Source Document")


class StockMoveLine(models.Model):
	_inherit = 'stock.move.line'

	soc_origin = fields.Char(related="picking_id.origin", string="Source Document")