from odoo import models, fields, _
from odoo.exceptions import UserError


class StockInternalTransfer(models.Model):
	_name = 'stock.internal.transfer.wizard'
	_description = 'Stock Internal Transfer'

	product_qty_ids = fields.One2many('stock.qty.internal.transfer.wizard', 'transfer_id', string='Product')

	def action_confirm(self):
		current_company = self.env.company 
		warehouse = self.env['stock.warehouse'].search([
		    ('company_id', '=', current_company.id)
		], limit=1)
		if not warehouse:
		    raise UserError(_("No warehouse found for company: %s") % current_company.name)

		stock_location = warehouse.lot_stock_id

		inventory_location = self.env['stock.location'].search([
		    ('usage', '=', 'inventory'),
		    ('company_id', '=', current_company.id),
		], limit=1)

		if not inventory_location:
		    raise UserError(
		        _("No Inventory Adjustment location found for company: %s") % current_company.name
		    )

		picking_type = self.env['stock.picking.type'].search([
		    ('code', '=', 'internal'),
		    ('warehouse_id', '=', warehouse.id),
		], limit=1)
		if not picking_type:
		    raise UserError(
		        _("No internal picking type found for warehouse: %s") % warehouse.name
		    )
		move_vals_list = []

		for line in self.product_qty_ids:

		    product_variant = line.product_id.product_variant_ids[:1]

		    if not product_variant:
		        raise UserError(
		            _("Product '%s' has no variants.") % line.product_id.name
		        )

		    available_qty = product_variant.with_context(
		        location=stock_location.id
		    ).qty_available

		    if available_qty < line.update_qty:


		        raise UserError(_(
		            "Not enough stock for product '%s'.\n\n"
		            "Available Qty: %s\n"
		            "Requested Qty: %s"
		        ) % (
		            line.product_id.display_name,
		            available_qty,
		            line.update_qty
		        ))

		    move_vals = {
		        'name': line.product_id.name,
		        'product_id': product_variant.id,
		        'product_uom': line.product_id.uom_id.id,
		        'product_uom_qty': line.update_qty,
		        'location_id': stock_location.id,
		        'location_dest_id': inventory_location.id,
		    }

		    move_vals_list.append((0, 0, move_vals))

		if not move_vals_list:
		    raise UserError(
		        _("Please add at least one product with a valid quantity.")
		    )

		picking = self.env['stock.picking'].create({
		    'picking_type_id': picking_type.id,
		    'location_id': stock_location.id,
		    'location_dest_id': inventory_location.id,
		    'move_ids': move_vals_list,
		    'origin': 'Stock Internal Transfer Wizard',
		    'company_id': current_company.id,
		})

		picking.action_confirm()

		for move in picking.move_ids:
		    move.quantity_done = move.product_uom_qty
		
		picking.with_context(
		    skip_backorder=True,
		    skip_immediate=True
		).button_validate()

		return {
		    'type': 'ir.actions.act_window',
		    'name': _('Internal Transfer'),
		    'res_model': 'stock.picking',
		    'res_id': picking.id,
		    'view_mode': 'form',
		    'target': 'current',
		}


class StockQtyInternalTransfer(models.Model):
	_name = 'stock.qty.internal.transfer.wizard'

	product_id = fields.Many2one('product.template', string="Product")
	update_qty = fields.Float(string='Quantity')
	transfer_id = fields.Many2one('stock.internal.transfer.wizard', string="Transfer")