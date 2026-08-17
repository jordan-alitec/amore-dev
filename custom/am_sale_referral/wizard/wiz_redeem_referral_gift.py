# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError

import logging

_logger = logging.getLogger(__name__)


class WizRedeemReferralGift(models.TransientModel):
    _name = 'wiz.redeem.referral.gift'
    _description = 'Redeem Referral Gift'

    sale_order_id = fields.Many2one('sale.order', readonly=True)
    available_rule_ids = fields.Many2many('referral.rule', string='Available Rules')
    multiple_rules = fields.Boolean()
    referral_rule_id = fields.Many2one(
        'referral.rule',
        string='Referral Rule',
    )

    def action_confirm(self):
        self.ensure_one()
        order = self.sale_order_id
        rule = self.referral_rule_id
        tier = rule._get_matching_tier(order)
        if not tier:
            raise UserError(_("No tier matches the products in this order for the selected rule."))
        if tier.recipient == 'both' and tier.new_member_product_ids:
            # Open gift selection wizard; it will store rule/tier on the order on confirm
            return order._open_gift_select_wizard(
                products=tier.new_member_product_ids,
                max_qty=max(tier.new_member_qty, 1),
                rule=rule,
                tier=tier,
            )
        else:
            order.referral_rule_id = rule
            order.referral_tier_id = tier
        return True
