# -*- coding: utf-8 -*-

from odoo import models


class WizSalePayment(models.TransientModel):
    _inherit = 'wiz.sale.payment'

    def action_confirm(self):
        action = super().action_confirm()

        invoice = self.sale_id.invoice_ids[:1]
        if not invoice:
            return action

        report_url = (
            f'{self.env.user.get_base_url()}/report/pdf/amore_print.report_amore_sale_receipt/{invoice.id}'
        )
        return {
            'type': 'ir.actions.client',
            'tag': 'open_invoice_and_receipt',
            'context': {
                'report_url': report_url,
                'invoice_action': action,
            },
        }
