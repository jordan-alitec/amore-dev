from odoo import api, fields, models, _
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError

import logging

_logger = logging.getLogger(__name__)


class Partner(models.Model):
    _inherit = 'res.partner'

    has_referral_voucher = fields.Boolean(
        string='Has Referral Voucher',
        compute='_compute_has_referral_voucher',
    )

    has_member_gift_voucher = fields.Boolean(
        string='Has Member Gift Voucher',
        compute='_compute_has_member_gift_voucher',
    )

    gift_voucher_count = fields.Integer(
        string='Gift Voucher Count',
        compute='_compute_gift_voucher_count',
    )

    has_referral_as_new_member = fields.Boolean(
        string='Has Referral As New Member',
        compute='_compute_has_referral_as_new_member',
    )

    def _compute_has_referral_voucher(self):
        for rec in self:
            rec.has_referral_voucher = bool(
                self.env['referral.voucher'].search_count([
                    ('referrer_id', '=', rec.id), ('state', '=', 'new'),
                    *self.env['referral.voucher']._within_window_domain(),
                ])
            )

    def _compute_has_member_gift_voucher(self):
        for rec in self:
            rec.has_member_gift_voucher = bool(
                self.env['referral.member.voucher'].search_count([
                    ('new_member_id', '=', rec.id),
                    ('state', '=', 'new'),
                    *self.env['referral.member.voucher']._within_window_domain(),
                ])
            )

    def _compute_gift_voucher_count(self):
        for rec in self:
            rec.gift_voucher_count = self.env['referral.member.voucher'].search_count([
                ('new_member_id', '=', rec.id),
                ('state', '!=', 'cancelled'),
            ])

    def _compute_has_referral_as_new_member(self):
        for rec in self:
            rec.has_referral_as_new_member = bool(
                self.env['referral.voucher'].search_count([
                    ('new_member_id', '=', rec.id),
                    ('state', '!=', 'cancelled'),
                ])
            )

    def button_generate_referral(self):
        self.ensure_one()

        if not self.introducer_id:
            raise UserError(_("No introducer for this member. Please update the introducer first."))

        # Must be within 30 days of partner creation
        delta = (fields.Datetime.now() - self.create_date).days
        if delta > 30:
            raise UserError(_("Partner was created more than 30 days ago. No referral can be generated."))

        # Find all confirmed/done orders for this partner
        orders = self.env['sale.order'].search([
            ('partner_id', '=', self.id),
            ('state', 'in', ['sale', 'done']),
        ], order='date_order asc')

        # Keep only orders with at least one qualifying line (paid, non-trial, non-gift)
        qualifying = orders.filtered(
            lambda o: any(
                l.price_unit > 0
                and not l.product_id.is_trial
                and l.am_line_type not in ('referral_gift', 'deposit_paid')
                for l in o.order_line
            )
        )

        if not qualifying:
            raise UserError(_("No qualifying order found for this partner."))

        first_order = qualifying[0]

        # Find applicable referral rules for the qualifying order
        rules = first_order._get_active_referral_rules()
        order_divisions = first_order._get_order_divisions()
        rules = rules.filtered(lambda r: r.division in order_divisions)
        matched = [(r, r._get_matching_tier(first_order)) for r in rules]
        matched = [(r, t) for r, t in matched if t]

        if not matched:
            raise UserError(_("No referral rule applies to this order."))

        if self.env['referral.voucher'].search_count([
            ('new_member_id', '=', self.id),
            ('state', '!=', 'cancelled'),
        ]):
            raise UserError(_("A referral voucher already exists for this member."))

        vals = {
            'partner_id': self.id,
            'sale_order_id': first_order.id,
        }

        if len(matched) == 1:
            rule, tier = matched[0]
            vals.update({
                'step': 'show_tier',
                'selected_rule_id': rule.id,
                'tier_id': tier.id,
            })
        else:
            vals.update({
                'step': 'select_rule',
                'multiple_rules': True,
                'rule_line_ids': [(0, 0, {'rule_id': r.id}) for r, _t in matched],
            })

        wizard = self.env['wiz.generate.referral'].create(vals)
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'wiz.generate.referral',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def _eligible_referred_gift(self):
        self.ensure_one()

        # Referrer: has a still-redeemable referral voucher within the 30-day window
        has_voucher = bool(
            self.env['referral.voucher'].search_count([
                ('referrer_id', '=', self.id),
                ('state', '=', 'new'),
                *self.env['referral.voucher']._within_window_domain(),
            ])
        )
        return 'referrer' if has_voucher else False
