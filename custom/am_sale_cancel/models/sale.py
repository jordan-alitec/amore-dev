from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
from datetime import datetime, timedelta, date
import pytz
import logging

_logger = logging.getLogger(__name__)

SALE_CANCEL_REVIEW_GROUP = 'am_master.group_spa_mship_manager'


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def action_am_cancel(self):
        self.ensure_one()

        if not self.env.user.has_group(SALE_CANCEL_REVIEW_GROUP):
            raise UserError('You are not allow to cancel a sale order.')

        self.action_reverse_conversion()
        
        if self.state == 'sale':
            tz = pytz.timezone('Asia/Singapore')
            order_date_utc = pytz.utc.localize(self.date_order)
            order_date_local = order_date_utc.astimezone(tz)
            order_date_local_date = order_date_local.date()

            current_time_utc = datetime.now(pytz.utc)
            current_time_local = current_time_utc.astimezone(tz)
            current_date_local = current_time_local.date()

            if order_date_local_date != current_date_local:
                wizard = self.env['wiz.cancel.confirm'].create({'sale_order_id': self.id})
                return {
                    'type': 'ir.actions.act_window',
                    'res_model': 'wiz.cancel.confirm',
                    'res_id': wizard.id,
                    'view_mode': 'form',
                    'target': 'new',
                }

            self.check_credit_package_usage()
            self.check_service_package_usage()

        return self.action_cancel()

    def _action_cancel(self):
        for order in self:
            done_pickings = order.picking_ids.filtered(lambda p: p.state == 'done')
            if done_pickings:
                order._rollback_done_pickings(done_pickings)

        res = super()._action_cancel()

        # Zero out ordered qty on all order lines
        for order in self:
            order.order_line.sudo().write({'product_uom_qty': 0})

        return res

    def _rollback_done_pickings(self, pickings):
        """
        Force-cancel validated delivery orders:
        1. Reset move_line qty_done to 0
        2. Reset moves and picking to draft
        3. Cancel the picking
        """
        for picking in pickings:
            picking.move_line_ids.sudo().write({'qty_done': 0})
            picking.move_ids.sudo().write({'state': 'draft'})
            picking.sudo().write({'state': 'draft'})
            picking.sudo().write({'state': 'cancel'})

    def check_credit_package_usage(self):
        self.ensure_one()

        credit_packages = self.env['credit.package'].search([
            ('sale_line_id', 'in', self.order_line.ids)
        ])

        for package in credit_packages:
            if package.amount < package.original_amount:
                raise UserError('Cannot cancel an order if the credit package has been used.')

    def check_service_package_usage(self):
        self.ensure_one()
        service_packages = self.env['service.package'].search([
            ('sale_line_id', 'in', self.order_line.ids)
        ])

        for package in service_packages:
            if package.qty < package.purchased_qty:
                raise UserError('Cannot cancel an order if the service package has been used.')
