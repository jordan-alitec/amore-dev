from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class StockRequest(models.Model):
    _name = 'stock.request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Stock Request'
    _order = 'name desc'
    _rec_name = 'name'

    name = fields.Char(
        'Reference', default='New', copy=False, readonly=True, index=True)

    state = fields.Selection([
        ('draft',      'Draft'),
        ('requested',  'Requested'),
        ('sent',       'Sent'),
        ('received',   'Received'),
        ('rejected',   'Rejected'),
        ('cancelled',  'Cancelled'),
    ], string='Status', default='draft', tracking=True, copy=False)

    # Requesting side (Company A)
    requesting_company_id = fields.Many2one(
        'res.company', string='Requesting Branch',
        required=True,
        default=lambda self: self.env.company,
        tracking=True)
    requesting_warehouse_id = fields.Many2one(
        'stock.warehouse', string='Requesting Warehouse',
        compute='_compute_requesting_warehouse', store=True,
        domain="[('company_id', '=', requesting_company_id)]")

    # Source side (Company B)
    source_company_id = fields.Many2one(
        'res.company', string='Source Branch',
        required=True, tracking=True)
    source_warehouse_id = fields.Many2one(
        'stock.warehouse', string='Source Warehouse',
        compute='_compute_source_warehouse', store=True,
        domain="[('company_id', '=', source_company_id)]")

    date_request = fields.Date('Request Date', default=fields.Date.today, required=True)
    date_required = fields.Date('Required By', tracking=True)
    notes = fields.Text('Notes')

    line_ids = fields.One2many(
        'stock.request.line', 'request_id', string='Request Lines', copy=True)

    # Pickings
    picking_b_id = fields.Many2one(
        'stock.picking', string='Source Delivery', copy=False, readonly=True, tracking=True)
    picking_a_id = fields.Many2one(
        'stock.picking', string='Receipt', copy=False, readonly=True, tracking=True)
    picking_b_state = fields.Selection(related='picking_b_id.state', string='Delivery Status')
    picking_a_state = fields.Selection(related='picking_a_id.state', string='Receipt Status')

    is_source_company = fields.Boolean(
        compute='_compute_is_source_company',
        string='Is Source Company',
    )
    is_requesting_company = fields.Boolean(
        compute='_compute_is_source_company',
        string='Is Requesting Company',
    )

    qty_locked = fields.Boolean('Quantities Locked', default=True, copy=False)

    # -------------------------------------------------------------------------
    # Constraints
    # -------------------------------------------------------------------------

    @api.constrains('requesting_company_id', 'source_company_id')
    def _check_different_companies(self):
        for rec in self:
            if rec.requesting_company_id == rec.source_company_id:
                raise ValidationError(_(
                    'The requesting branch and source branch must be different.'))

    # -------------------------------------------------------------------------
    # Computes
    # -------------------------------------------------------------------------

    def _compute_is_source_company(self):
        """Populate both company-role flags in one pass."""
        for rec in self:
            rec.is_source_company = rec.source_company_id == self.env.company
            rec.is_requesting_company = rec.requesting_company_id == self.env.company

    @api.depends('requesting_company_id')
    def _compute_requesting_warehouse(self):
        for rec in self:
            rec.requesting_warehouse_id = self.env['stock.warehouse'].search(
                [('company_id', '=', rec.requesting_company_id.id)], limit=1)

    @api.depends('source_company_id')
    def _compute_source_warehouse(self):
        for rec in self:
            rec.source_warehouse_id = self.env['stock.warehouse'].search(
                [('company_id', '=', rec.source_company_id.id)], limit=1)

    # -------------------------------------------------------------------------
    # ORM overrides
    # -------------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code('stock.request') or 'New'
                )
        return super().create(vals_list)

    # -------------------------------------------------------------------------
    # Actions
    # -------------------------------------------------------------------------

    def action_request(self):
        """Company A submits the request to Company B."""
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Only draft requests can be submitted.'))
            if not rec.line_ids:
                raise UserError(_('Please add at least one product line before submitting.'))
            rec.state = 'requested'

    def action_send(self):
        """Company B fills qty_transferred per line, then clicks Send.
        Creates an outgoing delivery (B warehouse → Customer location, partner = A)
        and immediately validates it (state = done).
        """
        for rec in self:
            if rec.state != 'requested':
                raise UserError(_('Only requested transfers can be sent.'))
            if not any(l.qty_transferred > 0 for l in rec.line_ids):
                raise UserError(_('Please specify at least one non-zero quantity.'))

            src_wh = rec.source_warehouse_id
            if not src_wh:
                raise UserError(_(
                    'No warehouse configured for source branch "%s".'
                ) % rec.source_company_id.name)

            picking_type = src_wh.out_type_id
            source_loc = src_wh.lot_stock_id
            dest_loc = self.env.ref('stock.stock_location_customers')
            partner = rec.requesting_company_id.partner_id

            picking = self.env['stock.picking'].sudo().create({
                'picking_type_id': picking_type.id,
                'location_id': source_loc.id,
                'location_dest_id': dest_loc.id,
                'partner_id': partner.id,
                'origin': rec.name,
                'request_id': rec.id,
            })

            for line in rec.line_ids:
                if line.qty_transferred <= 0:
                    continue
                move = self.env['stock.move'].sudo().create({
                    'name': line.product_id.display_name,
                    'picking_id': picking.id,
                    'product_id': line.product_id.id,
                    'product_uom_qty': line.qty_transferred,
                    'product_uom': line.product_uom_id.id,
                    'location_id': source_loc.id,
                    'location_dest_id': dest_loc.id,
                    'quantity_done': line.qty_transferred,
                })
                line.delivery_stock_move = move.id

            picking.sudo().with_context(skip_backorder=True)._action_done()

            rec.picking_b_id = picking
            rec.qty_locked = True
            rec.state = 'sent'

    def action_receive(self):
        """Company A confirms receipt.
        Creates an incoming receipt (Vendor location → A warehouse, partner = B)
        and immediately validates it (state = done).
        """
        for rec in self:
            if rec.state != 'sent':
                raise UserError(_('Only sent requests can be received.'))
            if rec.requesting_company_id != self.env.company:
                raise UserError(_('Only the requesting branch can confirm receipt.'))

            dest_wh = rec.requesting_warehouse_id
            if not dest_wh:
                raise UserError(_(
                    'No warehouse configured for requesting branch "%s".'
                ) % rec.requesting_company_id.name)

            picking_type = dest_wh.in_type_id
            source_loc = self.env.ref('stock.stock_location_suppliers')
            dest_loc = dest_wh.lot_stock_id
            partner = rec.source_company_id.partner_id

            picking = self.env['stock.picking'].sudo().create({
                'picking_type_id': picking_type.id,
                'location_id': source_loc.id,
                'location_dest_id': dest_loc.id,
                'partner_id': partner.id,
                'origin': rec.name,
                'request_id': rec.id,
            })

            for line in rec.line_ids:
                if line.qty_transferred <= 0:
                    continue
                move = self.env['stock.move'].sudo().create({
                    'name': line.product_id.display_name,
                    'picking_id': picking.id,
                    'product_id': line.product_id.id,
                    'product_uom_qty': line.qty_transferred,
                    'product_uom': line.product_uom_id.id,
                    'location_id': source_loc.id,
                    'location_dest_id': dest_loc.id,
                    'quantity_done': line.qty_transferred,
                })
                line.receive_stock_move = move.id

            picking.sudo().with_context(skip_backorder=True)._action_done()

            rec.picking_a_id = picking
            rec.state = 'received'

    def action_unlock_qty(self):
        """Allow the source branch to edit qty_transferred in sent state."""
        for rec in self:
            if rec.state != 'sent':
                raise UserError(_('Quantities can only be unlocked on sent requests.'))
            if rec.source_company_id != self.env.company:
                raise UserError(_('Only the source branch can unlock quantities.'))
            rec.qty_locked = False

    def action_update_qty(self):
        """Sync edited qty_transferred values back to the delivery and receipt pickings."""
        for rec in self:
            if rec.state != 'sent':
                raise UserError(_('Quantities can only be updated on sent requests.'))
            if rec.source_company_id != self.env.company:
                raise UserError(_('Only the source branch can update quantities.'))
            if rec.picking_a_id and rec.picking_a_id.state == 'done':
                raise UserError(_('The receipt has already been validated. Quantities cannot be updated.'))

            for line in rec.line_ids:
                # Delivery (picking_b) is already done: force-update qty_done on its move lines
                if line.delivery_stock_move:
                    delivery_move = self.env['stock.move'].sudo().browse(line.delivery_stock_move)
                    if delivery_move.exists():
                        delivery_move.sudo().write({'product_uom_qty': line.qty_transferred})
                        delivery_move.move_line_ids.sudo().write({'qty_done': line.qty_transferred})

                # Receipt (picking_a) may not exist yet; update only if present and not done
                if line.receive_stock_move:
                    receive_move = self.env['stock.move'].sudo().browse(line.receive_stock_move)
                    if receive_move.exists() and receive_move.state != 'done':
                        receive_move.sudo().write({'product_uom_qty': line.qty_transferred})
                        receive_move.move_line_ids.sudo().write({'qty_done': line.qty_transferred})

            rec.qty_locked = True

    def action_cancel(self):
        """Cancel a draft or requested transfer."""
        for rec in self:
            if rec.state not in ('draft', 'requested'):
                raise UserError(_('Only draft or requested transfers can be cancelled.'))
            rec.state = 'cancelled'

    def unlink(self):
        if not self.env.su:
            raise UserError(_('Stock requests cannot be deleted. Please cancel them instead.'))
        return super().unlink()

    def action_reject(self):
        """Source branch rejects after sending: zeroes out qty_done on the delivery order."""
        for rec in self:
            if rec.state != 'sent':
                raise UserError(_('Only sent transfers can be rejected.'))
            if rec.source_company_id != self.env.company:
                raise UserError(_('Only the source branch can reject a sent transfer.'))

            if rec.picking_b_id:
                rec.picking_b_id.sudo().move_line_ids.write({'qty_done': 0})

            rec.state = 'rejected'

    # -------------------------------------------------------------------------
    # Smart button actions
    # -------------------------------------------------------------------------

    def action_view_picking_b(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'form',
            'res_id': self.picking_b_id.id,
        }

    def action_view_picking_a(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'form',
            'res_id': self.picking_a_id.id,
        }
