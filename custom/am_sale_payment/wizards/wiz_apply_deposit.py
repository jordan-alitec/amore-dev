# -*- coding: utf-8 -*-
from odoo import api, fields, models, _

class WizApplyDeposit(models.TransientModel):
    _name = 'wiz.apply.deposit'
    _description = 'Wizard to Apply Deposit'

    sale_order_id = fields.Many2one('sale.order', required=True)
    partner_id = fields.Many2one('res.partner', related='sale_order_id.partner_id')
    deposit_id = fields.Many2one(
        'amore.customer.deposit', 
        string='Deposit', 
        required=True,
        domain="[('partner_id', '=', partner_id), ('state', '=', 'new'), ('applied_sale_id', '=', False)]"
    )

    def action_confirm(self):
        self.ensure_one()
        if self.deposit_id and self.sale_order_id:
            self.deposit_id.applied_sale_id = self.sale_order_id.id
            self.deposit_id.state = 'claimed'
