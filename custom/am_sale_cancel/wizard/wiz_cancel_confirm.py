# -*- coding: utf-8 -*-
from odoo import fields, models
from odoo.exceptions import UserError

SALE_CANCEL_REVIEW_GROUP = 'am_master.group_spa_mship_manager'


class WizCancelConfirm(models.TransientModel):
    _name = 'wiz.cancel.confirm'
    _description = 'Cancel Order — Date Override Confirmation'

    sale_order_id = fields.Many2one('sale.order', readonly=True)

    def action_confirm(self):
        self.ensure_one()
        if not self.env.user.has_group(SALE_CANCEL_REVIEW_GROUP):
            raise UserError('Only the Amore Spa / Membership Manager can review sale order cancellation.')
        order = self.sale_order_id
        order.check_credit_package_usage()
        order.check_service_package_usage()
        return order.action_cancel()
