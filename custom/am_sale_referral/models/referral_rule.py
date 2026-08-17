# -*- coding: utf-8 -*-
from odoo import models, fields, _
from odoo.exceptions import UserError


class ReferralRule(models.Model):
    _name = 'referral.rule'
    _description = 'Referral Rule'
    _order = 'sequence, id'

    name = fields.Char(string='Name', required=True)
    sequence = fields.Integer(string='Sequence', default=1)
    start_date = fields.Date(string='Start Date')
    end_date = fields.Date(string='End Date')
    active = fields.Boolean(string='Active', default=True)
    division = fields.Selection([
        ('fitness', 'Fitness'),
        ('wellness', 'Wellness'),
        ('pt', 'Personal Trainer'),
    ], string='Division', required=True)
    rule_type = fields.Selection([
        ('by_month', 'By Month'),
        ('by_value', 'By Value'),
    ], string='Rule Type', required=True)
    tier_ids = fields.One2many('referral.rule.tier', 'rule_id', string='Tiers')


    def _get_qualifying_value(self, order):
        """Return the qualifying metric for this rule from the given order.

        For by_value: sum of price_subtotal of qualifying lines in this division.
        For by_month: total months of qualifying products in this division.
        """
        self.ensure_one()
        lines = order.order_line.filtered(
            lambda l: l.product_id.division == self.division
            and l.am_line_type not in ('referral_gift', 'deposit_paid')
            and l.price_unit > 0
            and not l.product_id.is_trial
        )
        if self.rule_type == 'by_value':
            return sum(lines.mapped('price_subtotal'))
        # by_month — normalise product duration to months
        total = 0.0
        for line in lines:
            duration = line.product_id.duration or 0
            unit = line.product_id.duration_unit or 'month'
            if unit == 'month':
                total += duration
            elif unit == 'week':
                total += duration / 4.33
            elif unit == 'day':
                total += duration / 30.0
        return total

    def _get_matching_tier(self, order):
        """Return the highest tier whose min_value <= qualifying value, or False."""
        self.ensure_one()
        value = self._get_qualifying_value(order)
        for tier in self.tier_ids.sorted('min_value', reverse=True):
            if value >= tier.min_value:
                return tier
        return False


class ReferralRuleTier(models.Model):
    _name = 'referral.rule.tier'
    _description = 'Referral Rule Tier'
    _order = 'min_value desc'

    rule_id = fields.Many2one('referral.rule', string='Rule', required=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    min_value = fields.Float(
        string='Min Value',
        default=0,
        help='Minimum months (by_month) or amount (by_value) to qualify for this tier (inclusive)',
    )
    recipient = fields.Selection([
        ('referrer', 'Referrer Only'),
        ('both', 'Both'),
    ], string='Recipient', required=True)
    referrer_product_ids = fields.Many2many(
        'product.product',
        'referral_tier_referrer_product_rel',
        'tier_id', 'product_id',
        string='Referrer Gifts',
    )
    referrer_qty = fields.Integer(
        string='Referrer Qty',
        default=1,
        help='Number of referrer gifts the referrer may pick when redeeming.',
    )
    new_member_product_ids = fields.Many2many(
        'product.product',
        'referral_tier_new_member_product_rel',
        'tier_id', 'product_id',
        string='New Member Gifts',
    )
    new_member_qty = fields.Integer(
        string='New Member Qty',
        default=1,
        help='Number of new member gifts the new member may pick when redeeming.',
    )
