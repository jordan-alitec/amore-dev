from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    locker_branch_id = fields.Many2one('branch.locker', string='Locker Branch', help='The locker branch associated with this sale order.')
    new_expiry_date = fields.Date(string='New Expiry Date', help='The new expiry date for the locker rental.')
    old_expiry_date = fields.Date(string='Previous Expiry Date', help='The previous expiry date for the locker rental.')
    old_rental_start_date = fields.Date(
        string='Previous Rental Start Date',
        help='The authoritative rental start restored if this order is cancelled.',
    )
    old_rental_order_id = fields.Many2one(
        'sale.order',
        string='Previous Applied Rental Order',
        copy=False,
    )
    old_locker_blocked = fields.Boolean(copy=False)
    applied_rental_start_date = fields.Date(copy=False, readonly=True)
    applied_locker_blocked = fields.Boolean(copy=False, readonly=True)
    old_rental_partner_id = fields.Many2one('res.partner', string='Previous Rental Member', help='The previous rental member associated with this locker branch.')


    def update_stop_add_package(self):
        self.ensure_one()
        super().update_stop_add_package()
        if self.locker_branch_id:
            self.stop_add_package = True

    def _locker_matches_draft_snapshot(self, locker):
        self.ensure_one()
        return (
            locker.partner_id == self.old_rental_partner_id
            and locker.rental_start_date == self.old_rental_start_date
            and locker.expiry_date == self.old_expiry_date
            and locker.rental_order_id == self.old_rental_order_id
            and locker.blocked == self.old_locker_blocked
        )

    def _locker_matches_applied_lifecycle(self, locker):
        self.ensure_one()
        return (
            locker.rental_order_id == self
            and locker.partner_id == self.partner_id
            and locker.rental_start_date == self.applied_rental_start_date
            and locker.expiry_date == self.new_expiry_date
            and locker.blocked == self.applied_locker_blocked
        )

    def _raise_stale_locker_order(self):
        raise UserError(
            'The locker rental changed after this order was drafted. '
            'Create a new rental order from the current locker.'
        )

    def _cancellation_restore_values(self, cancellation_ids):
        """Return the first still-approved predecessor lifecycle."""
        self.ensure_one()
        predecessor = self.old_rental_order_id
        snapshot_order = self
        visited = {self.id}
        while predecessor and (
            predecessor.id in cancellation_ids
            or predecessor.state not in ("sale", "done")
        ):
            if predecessor.id in visited:
                self._raise_stale_locker_order()
            visited.add(predecessor.id)
            snapshot_order = predecessor
            predecessor = predecessor.old_rental_order_id
        return {
            'partner_id': snapshot_order.old_rental_partner_id.id,
            'expiry_date': snapshot_order.old_expiry_date,
            'rental_start_date': snapshot_order.old_rental_start_date,
            'rental_order_id': predecessor.id,
            'blocked': snapshot_order.old_locker_blocked,
        }

    def action_confirm(self):
        locker_orders = self.filtered(lambda order: order.locker_branch_id)
        lockers = locker_orders.mapped('locker_branch_id')
        lockers._lock_rental_lifecycle()
        for order in locker_orders:
            if not order._locker_matches_draft_snapshot(order.locker_branch_id):
                order._raise_stale_locker_order()

        res = super(SaleOrder, self).action_confirm()

        for order in locker_orders:
            locker = order.locker_branch_id
            locker.invalidate_recordset()
            if not order._locker_matches_draft_snapshot(locker):
                order._raise_stale_locker_order()
            is_extension = (
                order.old_rental_partner_id
                and order.old_rental_partner_id == order.partner_id
            )
            applied_start = (
                order.old_rental_start_date
                if is_extension
                else locker._get_rental_business_date()
            )
            vals = {
                'partner_id': order.partner_id.id,
                'expiry_date': order.new_expiry_date,
                'rental_start_date': applied_start,
                'rental_order_id': order.id,
            }
            locker._with_trusted_rental_lifecycle_write().write(vals)
            order.write({
                'applied_rental_start_date': applied_start,
                'applied_locker_blocked': locker.blocked,
            })
            message = f'Rental updated from {order.old_expiry_date} to {order.new_expiry_date} by Sales Order {order.name}.'
            locker.message_post(body=message)
        return res

    def action_cancel(self):
        locker_orders = self.filtered(lambda order: order.locker_branch_id)
        lockers = locker_orders.mapped('locker_branch_id') | self.env[
            'branch.locker'
        ].search([('rental_order_id', 'in', self.ids)])
        lockers._lock_rental_lifecycle()
        cancellation_ids = set(self.ids)
        restore_plans = []
        for locker in lockers:
            order = locker.rental_order_id
            if not order or order.id not in cancellation_ids:
                continue
            if not order._locker_matches_applied_lifecycle(locker):
                order._raise_stale_locker_order()
            restore_plans.append(
                (order, locker, order._cancellation_restore_values(cancellation_ids))
            )

        res = True
        for order in self.filtered(lambda candidate: candidate.state != 'cancel'):
            res = super(SaleOrder, order).action_cancel()

        for order, locker, vals in restore_plans:
            locker.invalidate_recordset()
            if not order._locker_matches_applied_lifecycle(locker):
                order._raise_stale_locker_order()
            locker._with_trusted_rental_lifecycle_write().write(vals)
            restored_order = self.env['sale.order'].browse(
                vals.get('rental_order_id')
            )
            if restored_order:
                restored_order.locker_branch_id = locker
            message = f'Rental reverted to {order.old_expiry_date} by Sales Order {order.name} cancellation.'
            locker.message_post(body=message)
        return res
