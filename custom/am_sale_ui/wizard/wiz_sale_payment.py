# -*- coding: utf-8 -*-
from odoo import models
import logging

_logger = logging.getLogger(__name__)


class WizSalePayment(models.TransientModel):
    _inherit = 'wiz.sale.payment'

    def action_confirm(self):
        action = super().action_confirm()
        view_id = self.env.ref('am_sale_ui.view_sale_order_pos_form').id

        # Another module may wrap the act_window inside an ir.actions.client
        # (e.g. open_invoice_and_receipt). Patch whichever level holds the sale order action.
        if action.get('type') == 'ir.actions.client' and action.get('context', {}).get('invoice_action'):
            action['context']['invoice_action']['views'] = [(view_id, 'form')]
        else:
            action['views'] = [(view_id, 'form')]

        return action
