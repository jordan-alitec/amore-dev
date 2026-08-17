# -*- coding: utf-8 -*-
from odoo import fields, models, _
from odoo.exceptions import UserError


class WizPayDeposit(models.TransientModel):
    _name = 'wiz.pay.deposit'
    _description = 'Pay Deposit'

    sale_order_id = fields.Many2one('sale.order', readonly=True)
    currency_id = fields.Many2one(related='sale_order_id.currency_id')
    amount = fields.Monetary('Deposit Amount')

    def action_confirm(self):
        self.ensure_one()
        if not self.amount:
            raise UserError(_('Please enter a deposit amount.'))
        deposit_product_str = self.env['ir.config_parameter'].sudo().get_param('am.deposit.product')
        if not deposit_product_str:
            raise UserError(_('Deposit product is not configured. Please check System Configuration.'))
        product = self.env['product.product'].browse(int(deposit_product_str))
        self.env['sale.order.line'].create({
            'order_id': self.sale_order_id.id,
            'product_id': product.id,
            'product_uom_qty': 1,
            'price_unit': self.amount,
            'tax_id': [(5, 0, 0)],
            'line_locked': True,
            'am_line_type': 'deposit_paid',
        })
        self.sale_order_id.update_stop_add_package()
        return True
