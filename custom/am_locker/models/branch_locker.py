from odoo import _, api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging
import pytz

_logger = logging.getLogger(__name__)

_TRUSTED_RENTAL_LIFECYCLE_TOKEN = object()


class BranchLocker(models.Model):
    _inherit = 'branch.locker'
    row = fields.Integer(string='Row')
    column = fields.Integer(string='Column')
    is_available = fields.Boolean(string='Available', compute='_compute_is_available')
    expiry_date = fields.Date(string='Expiry Date', tracking=True)
    rental_start_date = fields.Date(
        string='Rental Start Date',
        tracking=True,
        default=False,
        help='Authoritative start captured when a new locker rental is confirmed.',
    )
    rental_order_id = fields.Many2one(
        'sale.order',
        string='Applied Rental Order',
        copy=False,
        tracking=True,
        ondelete='set null',
        help='Latest confirmed order that still owns this locker lifecycle.',
    )
    branch_locker_config_id = fields.Many2one('locker.branch.config', string='Locker Branch Config', ondelete='cascade')
    membership = fields.Char(string='Membership', related='partner_id.membership')

    cell_member_display = fields.Char(string='Cell Member Display', compute='_compute_cell_member_display')

    @api.depends('partner_id', 'partner_id.membership')
    def _compute_cell_member_display(self):
        for locker in self:
            if locker.partner_id:
                name = locker.partner_id.membership and f"{locker.partner_id.name} [{locker.partner_id.membership}]" or locker.partner_id.name
                locker.cell_member_display = name
            else:
                locker.cell_member_display = "Empty"

    blocked = fields.Boolean(string='Blocked', default=False, tracking=True)
    state = fields.Selection([
        ('available', 'Available'), # Green
        ('occupied', 'Occupied'),   # Blue
        ('expired', 'Expired'),     # Red
        ('blocked', 'Blocked')      # Black
    ], string='State', compute='_compute_state', tracking=True)

    @api.depends('blocked', 'partner_id', 'expiry_date')
    def _compute_state(self):
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.blocked:
                rec.state = 'blocked'
            elif not rec.partner_id:
                rec.state = 'available'
            elif rec.expiry_date and rec.expiry_date < today:
                rec.state = 'expired'
            else:
                rec.state = 'occupied'

    @api.depends('partner_id')
    def _compute_is_available(self):
        for locker in self:
            locker.is_available = not bool(locker.partner_id)

    def action_open_locker_popup(self):
        """Open this locker record in popup form view"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'branch.locker',
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
            'context': self.env.context,
        }

    def action_open_update_wizard(self):
        """Open the update member locker wizard, or block if wrong company."""
        self.ensure_one()
        if self.branch_locker_config_id.company_id != self.env.company:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'message': "Not authorised to modify this locker (wrong branch)",
                    'type': 'warning',
                    'sticky': False,
                },
            }
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'wiz.update.member.locker',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {
                'default_locker_id': self.id,
                'default_partner_id': self.partner_id.id if self.partner_id else False,
                'default_blocked': self.blocked,
            },
        }

    def button_rental_create(self, partner_id=None):
        """Open wizard to renew locker rental"""

        self.ensure_one()
        user = self.env.user
        if not user.has_group('am_master.group_branch_manager') and not user.has_group('am_master.group_wellness_therapist'):
            raise UserError(_("You do not have permission to renew locker rental."))

        if self.blocked:
            raise UserError("Locker is blocked and cannot be rented.")
        
        partner_id = partner_id or self.partner_id or False

        wiz_id = self.env['wiz.renew.rental'].create({
            'locker_id': self.id,
            'partner_id': partner_id and partner_id.id or False,
        })
        action = {
            'type': 'ir.actions.act_window',
            'res_model': 'wiz.renew.rental',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'res_id': wiz_id.id,
            'target': 'new',
        }
        return action


    def create_order(self, partner_id, qty):
        self.ensure_one()
        if not partner_id:
            raise UserError("Member must be selected to create rental order.")
        if not qty or qty <= 0:
            raise UserError("Quantity must be greater than zero to create rental order.")

        if partner_id != self.partner_id and self.state == 'occupied':
            raise UserError("Locker is already occupied by another member.")

        rental_product = self.env['ir.config_parameter'].sudo().get_param('locker.rental.product')
        if not rental_product:
            raise UserError("Locker rental product is not configured. Please contact the administrator.")

        product_id = self.env['product.product'].browse(int(rental_product))

        if self.partner_id == partner_id:
            new_expiry_date = self.expiry_date and fields.Date.add(self.expiry_date, months=qty) or fields.Date.add(fields.Date.context_today(self), months=qty)
        else:
            new_expiry_date = fields.Date.add(fields.Date.context_today(self), months=qty)

        order_vals = {
            'partner_id': partner_id.id,
            'locker_branch_id': self.id,
            'old_expiry_date': self.expiry_date,
            'old_rental_start_date': self.rental_start_date,
            'old_rental_order_id': self.rental_order_id.id,
            'old_locker_blocked': self.blocked,
            'new_expiry_date': new_expiry_date,
            'old_rental_partner_id': self.partner_id.id,
            'order_line': [(0, 0, {
                'product_id': product_id.id,
                'product_uom_qty': qty})],
        }
        sale_order = self.env['sale.order'].create(order_vals)
        sale_order.update_stop_add_package()

        action = {
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'view_mode': 'form',
            'res_id': sale_order.id,
            'target': 'current',
        }
        return action

    def _lock_rental_lifecycle(self):
        ids = sorted(self.ids)
        if not ids:
            return self
        self.env.cr.execute(
            "SELECT id FROM branch_locker WHERE id = ANY(%s) "
            "ORDER BY id FOR UPDATE",
            [ids],
        )
        self.invalidate_recordset(
            [
                'partner_id',
                'rental_start_date',
                'expiry_date',
                'rental_order_id',
                'blocked',
            ]
        )
        return self

    def _with_trusted_rental_lifecycle_write(self):
        return self.with_context(
            _am_locker_rental_lifecycle_token=_TRUSTED_RENTAL_LIFECYCLE_TOKEN
        )

    def _is_trusted_rental_lifecycle_write(self):
        return (
            self.env.context.get("_am_locker_rental_lifecycle_token")
            is _TRUSTED_RENTAL_LIFECYCLE_TOKEN
        )

    def _get_rental_business_date(self, confirmation_at=None):
        self.ensure_one()
        company = (
            self.branch_locker_config_id.company_id
            or self.company_id
            or self.env.company
        )
        timezone = pytz.timezone(company.partner_id.tz or 'UTC')
        confirmation_at = fields.Datetime.to_datetime(
            confirmation_at or fields.Datetime.now()
        )
        if confirmation_at.tzinfo is None:
            confirmation_at = pytz.UTC.localize(confirmation_at)
        return confirmation_at.astimezone(timezone).date()
