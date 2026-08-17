# -*- coding: utf-8 -*-
from odoo import api, fields, models


class WizMessageBeforePayment(models.TransientModel):
    _inherit = 'wiz.message.before.payment'

    show_referral_warning = fields.Boolean(compute='_compute_referral_warnings')
    multiple_referral_rules = fields.Boolean(compute='_compute_referral_warnings')
    referral_rule_name = fields.Char(compute='_compute_referral_warnings')

    @api.depends('sale_id')
    def _compute_referral_warnings(self):
        for rec in self:
            rec.show_referral_warning = False
            rec.multiple_referral_rules = False
            rec.referral_rule_name = False

            order = rec.sale_id
            if not order or not order.partner_id.introducer_id:
                continue

            # Partner must be within 30 days of creation
            delta = (fields.Datetime.now() - order.partner_id.create_date).days
            if delta > 30:
                continue

            # Must be first qualifying order
            other_qualifying = self.env['sale.order.line'].search_count([
                ('order_id.partner_id', '=', order.partner_id.id),
                ('order_id.state', 'in', ['sale', 'done']),
                ('order_id', '!=', order.id),
                ('price_unit', '>', 0),
                ('product_id.is_trial', '=', False),
                ('am_line_type', 'not in', ['referral_gift', 'deposit_paid']),
            ])
            existing_mv = self.env['referral.member.voucher'].search_count([
                ('new_member_id', '=', order.partner_id.id),
                ('state', '!=', 'cancelled'),
            ])
            if other_qualifying > 0 or existing_mv > 0:
                continue

            # Find matching rules (sorted by sequence, id)
            rules = order._get_active_referral_rules()
            order_divisions = order._get_order_divisions()
            rules = rules.filtered(lambda r: r.division in order_divisions)
            matched = [(r, r._get_matching_tier(order)) for r in rules]
            matched = [(r, t) for r, t in matched if t]

            if not matched:
                continue

            rec.show_referral_warning = True
            rec.referral_rule_name = matched[0][0].name
            rec.multiple_referral_rules = len(matched) > 1
