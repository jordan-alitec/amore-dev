# -*- coding: utf-8 -*-
from odoo import fields, models, _
from odoo.exceptions import UserError


class WizRedeemMemberGift(models.TransientModel):
    _name = 'wiz.redeem.member.gift'
    _description = 'Redeem Member Gift Voucher'

    sale_order_id = fields.Many2one('sale.order', readonly=True)
    available_voucher_ids = fields.Many2many('referral.member.voucher', string='Available Vouchers')
    voucher_id = fields.Many2one(
        'referral.member.voucher',
        string='Gift Voucher',
        required=True,
        domain="[('id', 'in', available_voucher_ids)]",
    )

    def action_confirm(self):
        self.ensure_one()
        order = self.sale_order_id
        tier = self.voucher_id.tier_id
        if tier.new_member_product_ids:
            return order._open_gift_select_wizard(
                products=tier.new_member_product_ids,
                max_qty=max(tier.new_member_qty, 1),
                member_voucher=self.voucher_id,
            )
        else:
            self.voucher_id.write({'state': 'claimed'})
        return True
