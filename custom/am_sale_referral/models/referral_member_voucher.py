# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models

from .referral_voucher import REDEMPTION_WINDOW_DAYS


class ReferralMemberVoucher(models.Model):
    _name = 'referral.member.voucher'
    _description = 'Referred Member Gift Voucher'

    new_member_id = fields.Many2one('res.partner', string='New Member', required=True)
    new_member_membership = fields.Char(
        related='new_member_id.membership', string='New Member Membership ID', readonly=True)
    sale_id = fields.Many2one('sale.order', string='Qualifying Order', required=True)
    referral_rule_id = fields.Many2one('referral.rule', string='Referral Rule')
    tier_id = fields.Many2one('referral.rule.tier', string='Tier')
    date = fields.Date(string='Date', required=True)
    state = fields.Selection([
        ('new', 'New'),
        ('claimed', 'Claimed'),
        ('expired', 'Expired'),
        ('cancelled', 'Cancelled'),
    ], string='State', default='new', required=True)
    member_sale_line_id = fields.Many2one('sale.order.line', string='Redemption Sale Line')

    @api.model
    def _within_window_domain(self):
        """Domain fragment restricting to member gift vouchers still within the
        redemption window, measured from the new member's purchase date.
        Only 'new' vouchers are included — claimed, expired and cancelled
        are all excluded."""
        cutoff = fields.Datetime.now() - timedelta(days=REDEMPTION_WINDOW_DAYS)
        return [('state', '=', 'new'), ('sale_id.date_order', '>=', cutoff)]
