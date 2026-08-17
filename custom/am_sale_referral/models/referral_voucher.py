# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models
import logging
_logger = logging.getLogger(__name__)

# Number of days from the new member's purchase date within which a referral
# gift may still be redeemed. Shared by referral.voucher and referral.member.voucher.
REDEMPTION_WINDOW_DAYS = 30


class ReferralVoucher(models.Model):
    _name = 'referral.voucher'
    _description = 'Referrer Voucher'
    _rec_name = 'new_member_id'

    def name_get(self):
        return [(rec.id, f"{rec.new_member_id.name}, (id={rec.id})") for rec in self]

    referrer_id = fields.Many2one('res.partner', string='Referrer', required=True)
    referrer_membership = fields.Char(
        related='referrer_id.membership', string='Referrer Membership ID', readonly=True)
    new_member_id = fields.Many2one('res.partner', string='New Member', required=True)
    new_member_membership = fields.Char(
        related='new_member_id.membership', string='New Member Membership ID', readonly=True)
    sale_id = fields.Many2one('sale.order', string='Sale Order', required=True)
    referrer_sale_line_id = fields.Many2one('sale.order.line', string='Referrer Sale Line')
    referral_rule_id = fields.Many2one('referral.rule', string='Referral Rule')
    tier_id = fields.Many2one('referral.rule.tier', string='Tier')
    date = fields.Date(string='Date', required=True)
    state = fields.Selection([
        ('new', 'New'),
        ('claimed', 'Claimed'),
        ('expired', 'Expired'),
        ('cancelled', 'Cancelled'),
    ], string='State', default='new', required=True)

    @api.model
    def _cron_expire_vouchers(self):
        cutoff = fields.Datetime.now() - timedelta(days=REDEMPTION_WINDOW_DAYS)

        self.env['referral.voucher'].sudo().search([
            ('state', '=', 'new'),
            ('create_date', '<', cutoff),
        ]).write({'state': 'expired'})

        self.env['referral.member.voucher'].sudo().search([
            ('state', '=', 'new'),
            ('create_date', '<', cutoff),
        ]).write({'state': 'expired'})

    @api.model
    def _within_window_domain(self):
        """Domain fragment restricting to vouchers still within the redemption
        window, measured from the new member's purchase date (the qualifying
        sale order's ``date_order``). Only 'new' vouchers are included —
        claimed, expired and cancelled are all excluded."""
        cutoff = fields.Datetime.now() - timedelta(days=REDEMPTION_WINDOW_DAYS)
        return [('state', '=', 'new'), ('sale_id.date_order', '>=', cutoff)]
