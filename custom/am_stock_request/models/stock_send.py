from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class StockSend(models.Model):
    _name = 'stock.send'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Stock Send'
    _order = 'name desc'
    _rec_name = 'name'

    name = fields.Char(
        'Reference', default='New', copy=False, readonly=True, index=True)

    state = fields.Selection([
        ('draft',     'Draft'),
        ('sent',      'Sent'),
        ('received',  'Received'),
        ('rejected',  'Rejected'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', tracking=True, copy=False)

    # Sending side (Company A)
    sending_company_id = fields.Many2one(
        'res.company', string='Sending Branch',
        required=True,
        default=lambda self: self.env.company,
        tracking=True)
    sending_warehouse_id = fields.Many2one(
        'stock.warehouse', string='Sending Warehouse',
        compute='_compute_sending_warehouse', store=True,
        domain="[('company_id', '=', sending_company_id)]")

    # Receiving side (Company B)
    receiving_company_id = fields.Many2one(
        'res.company', string='Receiving Branch',
        required=True, tracking=True)
    receiving_warehouse_id = fields.Many2one(
        'stock.warehouse', string='Receiving Warehouse',
        compute='_compute_receiving_warehouse', store=True,
        domain="[('company_id', '=', receiving_company_id)]")

    date_send = fields.Date('Send Date', default=fields.Date.today, required=True)
    notes = fields.Text('Notes')

    line_ids = fields.One2many(
        'stock.send.line', 'send_id', string='Lines', copy=True)

    # Pickings
    picking_out_id = fields.Many2one(
        'stock.picking', string='Delivery', copy=False, readonly=True, tracking=True)
    picking_in_id = fields.Many2one(
        'stock.picking', string='Receipt', copy=False, readonly=True, tracking=True)
    picking_out_state = fields.Selection(related='picking_out_id.state', string='Delivery Status')
    picking_in_state = fields.Selection(related='picking_in_id.state', string='Receipt Status')

    is_sending_company = fields.Boolean(compute='_compute_company_roles', string='Is Sending Company')
    is_receiving_company = fields.Boolean(compute='_compute_company_roles', string='Is Receiving Company')

    qty_locked = fields.Boolean('Quantities Locked', default=True, copy=False)

    # -------------------------------------------------------------------------
    # Constraints
    # -------------------------------------------------------------------------

    @api.constrains('sending_company_id', 'receiving_company_id')
    def _check_different_companies(self):
        for rec in self:
            if rec.sending_company_id == rec.receiving_company_id:
                raise ValidationError(_(
                    'The sending branch and receiving branch must be different.'))

    # -------------------------------------------------------------------------
    # Computes
    # -------------------------------------------------------------------------

    def _compute_company_roles(self):
        for rec in self:
            rec.is_sending_company = rec.sending_company_id == self.env.company
            rec.is_receiving_company = rec.receiving_company_id == self.env.company

    @api.depends('sending_company_id')
    def _compute_sending_warehouse(self):
        for rec in self:
            rec.sending_warehouse_id = self.env['stock.warehouse'].search(
                [('company_id', '=', rec.sending_company_id.id)], limit=1)

    @api.depends('receiving_company_id')
    def _compute_receiving_warehouse(self):
        for rec in self:
            rec.receiving_warehouse_id = self.env['stock.warehouse'].search(
                [('company_id', '=', rec.receiving_company_id.id)], limit=1)

    # -------------------------------------------------------------------------
    # ORM overrides
    # -------------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code('stock.send') or 'New'
                )
        return super().create(vals_list)

    def unlink(self):
        if not self.env.su:
            raise UserError(_('Stock sends cannot be deleted. Please cancel them instead.'))
        return super().unlink()

    # -------------------------------------------------------------------------
    # Actions
    # -------------------------------------------------------------------------

    def action_send(self):
        """Company A dispatches goods: creates and validates an outgoing delivery."""
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Only draft sends can be dispatched.'))
            if not rec.line_ids:
                raise UserError(_('Please add at least one product line before sending.'))
            if not any(l.qty_send > 0 for l in rec.line_ids):
                raise UserError(_('Please specify at least one non-zero quantity.'))

            src_wh = rec.sending_warehouse_id
            if not src_wh:
                raise UserError(_(
                    'No warehouse configured for sending branch "%s".'
                ) % rec.sending_company_id.name)

            picking_type = src_wh.out_type_id
            source_loc = src_wh.lot_stock_id
            dest_loc = self.env.ref('stock.stock_location_customers')
            partner = rec.receiving_company_id.partner_id

            picking = self.env['stock.picking'].sudo().create({
                'picking_type_id': picking_type.id,
                'location_id': source_loc.id,
                'location_dest_id': dest_loc.id,
                'partner_id': partner.id,
                'origin': rec.name,
                'send_id': rec.id,
            })

            for line in rec.line_ids:
                if line.qty_send <= 0:
                    continue
                move = self.env['stock.move'].sudo().create({
                    'name': line.product_id.display_name,
                    'picking_id': picking.id,
                    'product_id': line.product_id.id,
                    'product_uom_qty': line.qty_send,
                    'product_uom': line.product_uom_id.id,
                    'location_id': source_loc.id,
                    'location_dest_id': dest_loc.id,
                    'quantity_done': line.qty_send,
                })
                line.delivery_stock_move = move.id

            picking.sudo().with_context(skip_backorder=True)._action_done()

            rec.picking_out_id = picking
            rec.qty_locked = True
            rec.state = 'sent'

    def action_accept(self):
        """Company B accepts: creates and validates an incoming receipt."""
        for rec in self:
            if rec.state != 'sent':
                raise UserError(_('Only sent dispatches can be accepted.'))
            if rec.receiving_company_id != self.env.company:
                raise UserError(_('Only the receiving branch can accept this send.'))

            dest_wh = rec.receiving_warehouse_id
            if not dest_wh:
                raise UserError(_(
                    'No warehouse configured for receiving branch "%s".'
                ) % rec.receiving_company_id.name)

            picking_type = dest_wh.in_type_id
            source_loc = self.env.ref('stock.stock_location_suppliers')
            dest_loc = dest_wh.lot_stock_id
            partner = rec.sending_company_id.partner_id

            picking = self.env['stock.picking'].sudo().create({
                'picking_type_id': picking_type.id,
                'location_id': source_loc.id,
                'location_dest_id': dest_loc.id,
                'partner_id': partner.id,
                'origin': rec.name,
                'send_id': rec.id,
            })

            for line in rec.line_ids:
                if line.qty_send <= 0:
                    continue
                move = self.env['stock.move'].sudo().create({
                    'name': line.product_id.display_name,
                    'picking_id': picking.id,
                    'product_id': line.product_id.id,
                    'product_uom_qty': line.qty_send,
                    'product_uom': line.product_uom_id.id,
                    'location_id': source_loc.id,
                    'location_dest_id': dest_loc.id,
                    'quantity_done': line.qty_send,
                })
                line.receive_stock_move = move.id

            picking.sudo().with_context(skip_backorder=True)._action_done()

            rec.picking_in_id = picking
            rec.state = 'received'

    def action_reject(self):
        """Company B rejects the incoming dispatch."""
        for rec in self:
            if rec.state != 'sent':
                raise UserError(_('Only sent dispatches can be rejected.'))
            if rec.receiving_company_id != self.env.company:
                raise UserError(_('Only the receiving branch can reject this send.'))
            rec.state = 'rejected'

    def action_cancel(self):
        """Cancel a draft send."""
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Only draft sends can be cancelled.'))
            rec.state = 'cancelled'

    def action_unlock(self):
        """Allow the sending branch to edit quantities in sent state."""
        for rec in self:
            if rec.state != 'sent':
                raise UserError(_('Quantities can only be unlocked on sent dispatches.'))
            if rec.sending_company_id != self.env.company:
                raise UserError(_('Only the sending branch can unlock quantities.'))
            rec.qty_locked = False

    def action_update_qty(self):
        """Sync edited qty_send values back to the delivery and receipt pickings."""
        for rec in self:
            if rec.state != 'sent':
                raise UserError(_('Quantities can only be updated on sent dispatches.'))
            if rec.sending_company_id != self.env.company:
                raise UserError(_('Only the sending branch can update quantities.'))
            if rec.picking_in_id and rec.picking_in_id.state == 'done':
                raise UserError(_(
                    'The receipt has already been validated. Quantities cannot be updated.'))

            for line in rec.line_ids:
                # Delivery is already done: force-update qty_done on its move lines
                if line.delivery_stock_move:
                    delivery_move = self.env['stock.move'].sudo().browse(line.delivery_stock_move)
                    if delivery_move.exists():
                        delivery_move.sudo().write({'product_uom_qty': line.qty_send})
                        delivery_move.move_line_ids.sudo().write({'qty_done': line.qty_send})

                # Receipt may not exist yet; update only if present and not done
                if line.receive_stock_move:
                    receive_move = self.env['stock.move'].sudo().browse(line.receive_stock_move)
                    if receive_move.exists() and receive_move.state != 'done':
                        receive_move.sudo().write({'product_uom_qty': line.qty_send})
                        receive_move.move_line_ids.sudo().write({'qty_done': line.qty_send})

            rec.qty_locked = True

    # -------------------------------------------------------------------------
    # Smart button actions
    # -------------------------------------------------------------------------

    def action_view_picking_out(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'form',
            'res_id': self.picking_out_id.id,
        }

    def action_view_picking_in(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'form',
            'res_id': self.picking_in_id.id,
        }
