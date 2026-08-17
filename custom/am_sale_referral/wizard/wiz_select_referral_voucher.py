# -*- coding: utf-8 -*-
from odoo import fields, models, _
from odoo.exceptions import UserError


class WizSelectReferralVoucher(models.TransientModel):
    _name = 'wiz.select.referral.voucher'
    _description = 'Select Referral Voucher'

    sale_order_id = fields.Many2one('sale.order', readonly=True)
    available_voucher_ids = fields.Many2many('referral.voucher', string='Available Vouchers')
    voucher_id = fields.Many2one('referral.voucher', string='Referral Voucher')

    def action_confirm(self):
        self.ensure_one()
        if not self.voucher_id:
            raise UserError(_("Please select a voucher."))
        order = self.sale_order_id
        tier = self.voucher_id.tier_id
        if tier.referrer_product_ids:
            return order._open_gift_select_wizard(
                products=tier.referrer_product_ids,
                max_qty=max(tier.referrer_qty, 1),
                voucher=self.voucher_id,
            )
        else:
            self.voucher_id.write({'state': 'claimed'})
        return True
