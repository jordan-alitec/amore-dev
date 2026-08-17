# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class WizGenerateReferralRuleLine(models.TransientModel):
    _name = 'wiz.generate.referral.rule.line'
    _description = 'Generate Referral – Rule Line'

    wizard_id = fields.Many2one('wiz.generate.referral', ondelete='cascade')
    rule_id = fields.Many2one('referral.rule', string='Rule', readonly=True)
    selected = fields.Boolean(string='Select')
    rule_division = fields.Selection(related='rule_id.division', string='Division', readonly=True)
    rule_type = fields.Selection(related='rule_id.rule_type', string='Type', readonly=True)


class WizGenerateReferral(models.TransientModel):
    _name = 'wiz.generate.referral'
    _description = 'Generate Referral Wizard'

    partner_id = fields.Many2one('res.partner', string='Member', readonly=True)
    sale_order_id = fields.Many2one('sale.order', string='Qualifying Order', readonly=True)
    step = fields.Selection([
        ('select_rule', 'Select Rule'),
        ('show_tier', 'Show Tier'),
    ], default='select_rule')

    # Step 1 – rule selection
    rule_line_ids = fields.One2many(
        'wiz.generate.referral.rule.line', 'wizard_id', string='Applicable Rules',
    )

    # Step 2 – tier display
    multiple_rules = fields.Boolean(readonly=True)
    selected_rule_id = fields.Many2one('referral.rule', string='Rule', readonly=True)
    tier_id = fields.Many2one('referral.rule.tier', string='Tier', readonly=True)
    tier_min_value = fields.Float(related='tier_id.min_value', string='Min Value', readonly=True)
    tier_recipient = fields.Selection(related='tier_id.recipient', string='Recipient', readonly=True)
    tier_referrer_product_ids = fields.Many2many(
        related='tier_id.referrer_product_ids', string='Referrer Gifts', readonly=True,
    )
    tier_referrer_qty = fields.Integer(related='tier_id.referrer_qty', string='Referrer Qty', readonly=True)
    tier_new_member_product_ids = fields.Many2many(
        related='tier_id.new_member_product_ids', string='New Member Gifts', readonly=True,
    )
    tier_new_member_qty = fields.Integer(related='tier_id.new_member_qty', string='New Member Qty', readonly=True)

    # ------------------------------------------------------------------ #
    # Navigation
    # ------------------------------------------------------------------ #

    def _reopen(self):
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_select_rule(self):
        self.ensure_one()
        selected = self.rule_line_ids.filtered('selected')
        if len(selected) != 1:
            raise UserError(_("Please select exactly one rule."))
        rule = selected.rule_id
        tier = rule._get_matching_tier(self.sale_order_id)
        self.write({
            'step': 'show_tier',
            'selected_rule_id': rule.id,
            'tier_id': tier.id if tier else False,
        })
        return self._reopen()

    def action_back(self):
        self.ensure_one()
        self.step = 'select_rule'
        return self._reopen()

    def action_generate_referral(self):
        self.ensure_one()
        order = self.sale_order_id
        rule = self.selected_rule_id
        tier = self.tier_id

        if self.env['referral.voucher'].search_count([
            ('new_member_id', '=', order.partner_id.id),
            ('state', '!=', 'cancelled'),
        ]):
            raise UserError(_("A referral voucher already exists for this member."))

        self.env['referral.voucher'].create({
            'referrer_id': order.partner_id.introducer_id.id,
            'new_member_id': order.partner_id.id,
            'sale_id': order.id,
            'referral_rule_id': rule.id,
            'tier_id': tier.id,
            'date': fields.Date.today(),
        })
        if tier.new_member_product_ids:
            self.env['referral.member.voucher'].create({
                'new_member_id': order.partner_id.id,
                'sale_id': order.id,
                'referral_rule_id': rule.id,
                'tier_id': tier.id,
                'date': fields.Date.today(),
            })
