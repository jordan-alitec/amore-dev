# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError

from .referral_voucher import REDEMPTION_WINDOW_DAYS

import logging

_logger = logging.getLogger(__name__)


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    am_line_type = fields.Selection(selection_add=[('referral_gift', 'Referral Gift')])

    def button_delete(self):
        # Reset referrer vouchers linked to this line
        vouchers = self.env['referral.voucher'].search([
            ('referrer_sale_line_id', '=', self.id),
            ('state', '=', 'claimed'),
        ])
        vouchers.write({'state': 'new', 'referrer_sale_line_id': False})
        # Reset member vouchers linked to this line
        member_vouchers = self.env['referral.member.voucher'].search([
            ('member_sale_line_id', '=', self.id),
            ('state', '=', 'claimed'),
        ])
        member_vouchers.write({'state': 'new', 'member_sale_line_id': False})
        return super().button_delete()


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    partner_eligible_referral_gift = fields.Selection([
        ('referrer', 'Referrer'),
    ], compute='_compute_partner_eligible_referral_gift')

    has_member_gift_voucher = fields.Boolean(
        string='Has Member Gift Voucher',
        compute='_compute_has_member_gift_voucher',
    )

    @api.depends('partner_id', 'order_line', 'state')
    def _compute_partner_eligible_referral_gift(self):
        for rec in self:
            rec.partner_eligible_referral_gift = (
                rec.partner_id._eligible_referred_gift() if rec.partner_id else False
            )

    @api.depends('partner_id')
    def _compute_has_member_gift_voucher(self):
        for rec in self:
            rec.has_member_gift_voucher = rec.partner_id.has_member_gift_voucher if rec.partner_id else False

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _get_active_referral_rules(self):
        """Return active referral rules valid for today."""
        today = fields.Date.today()
        return self.env['referral.rule'].search([
            ('active', '=', True),
            '|', ('start_date', '=', False), ('start_date', '<=', today),
            '|', ('end_date', '=', False), ('end_date', '>=', today),
        ], order='sequence, id')

    def _get_order_divisions(self):
        """Return the set of divisions present in the order's qualifying lines."""
        return set(
            self.order_line.filtered(
                lambda l: l.am_line_type not in ('referral_gift', 'deposit_paid')
                and l.price_unit > 0
                and not l.product_id.is_trial
            ).mapped('product_id.division')
        )

    def _open_gift_select_wizard(self, products, max_qty,
                                  voucher=None, member_voucher=None):
        """Open the gift-product selection wizard and return its window action."""
        wizard = self.env['wiz.select.gift.product'].create({
            'sale_order_id': self.id,
            'max_qty': max(max_qty, 1),
            'voucher_id': voucher.id if voucher else False,
            'member_voucher_id': member_voucher.id if member_voucher else False,
            'line_ids': [(0, 0, {'product_id': p.id}) for p in products],
        })
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'wiz.select.gift.product',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }


    def _notify_referrer_of_gift(self, referrer, new_member, purchase_date, voucher=None):
        """Post a chatter note on the referrer's partner record telling them a
        referral gift is now available, and by when it must be redeemed
        (30 days from the new member's purchase date).
        If a voucher record is provided and the referrer has an email address,
        also sends the referral voucher notification email."""
        if not (referrer and purchase_date):
            return
        deadline = purchase_date + timedelta(days=REDEMPTION_WINDOW_DAYS)
        referrer.message_post(body=_(
            "%(new_member)s, whom you referred, just made a qualifying purchase. "
            "Your referral gift is ready to redeem, until %(deadline)s "
            "(within %(days)s days of the purchase).",
            new_member=new_member.name,
            deadline=fields.Date.to_string(deadline),
            days=REDEMPTION_WINDOW_DAYS,
        ))
        if voucher and referrer.email:
            template = self.env.ref('am_sale_referral.mail_template_referral_voucher', raise_if_not_found=False)
            if template:
                template.send_mail(voucher.id, force_send=True)

    def _create_referral_gift_lines_for_referrer(self, order, products):
        """Create referral gift lines on order for the given products; return first line.
        Kept for backward compatibility; new code uses _open_gift_select_wizard."""
        first_line = None
        for product in products:
            sol = self.env['sale.order.line'].create({
                'order_id': order.id,
                'product_id': product.id,
                'product_uom_qty': 1,
                'price_unit': 0,
                'line_locked': True,
                'am_line_type': 'referral_gift',
            })
            if not first_line:
                first_line = sol
        return first_line

    # ------------------------------------------------------------------
    # Buttons
    # ------------------------------------------------------------------

    def button_redeem_referral_gift(self):
        self.ensure_one()
        eligibility = self.partner_eligible_referral_gift

        if eligibility == 'referrer':
            vouchers = self.env['referral.voucher'].search([
                ('referrer_id', '=', self.partner_id.id),
                ('state', '=', 'new'),
                *self.env['referral.voucher']._within_window_domain(),
            ])
            if len(vouchers) == 1:
                tier = vouchers.tier_id
                if tier.referrer_product_ids:
                    return self._open_gift_select_wizard(
                        products=tier.referrer_product_ids,
                        max_qty=max(tier.referrer_qty, 1),
                        voucher=vouchers,
                    )
                else:
                    vouchers.write({'state': 'claimed'})
            else:
                wizard = self.env['wiz.select.referral.voucher'].create({
                    'sale_order_id': self.id,
                    'available_voucher_ids': [(6, 0, vouchers.ids)],
                })
                return {
                    'type': 'ir.actions.act_window',
                    'res_model': 'wiz.select.referral.voucher',
                    'res_id': wizard.id,
                    'view_mode': 'form',
                    'target': 'new',
                }

    def button_redeem_member_gift_voucher(self):
        self.ensure_one()
        vouchers = self.env['referral.member.voucher'].search([
            ('new_member_id', '=', self.partner_id.id),
            ('state', '=', 'new'),
            *self.env['referral.member.voucher']._within_window_domain(),
        ])
        if not vouchers:
            raise UserError(_("No gift voucher available for this member."))

        if len(vouchers) == 1:
            tier = vouchers.tier_id
            if tier.new_member_product_ids:
                return self._open_gift_select_wizard(
                    products=tier.new_member_product_ids,
                    max_qty=max(tier.new_member_qty, 1),
                    member_voucher=vouchers,
                )
            else:
                vouchers.write({'state': 'claimed'})
        else:
            wizard = self.env['wiz.redeem.member.gift'].create({
                'sale_order_id': self.id,
                'available_voucher_ids': [(6, 0, vouchers.ids)],
            })
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'wiz.redeem.member.gift',
                'res_id': wizard.id,
                'view_mode': 'form',
                'target': 'new',
            }

    # ------------------------------------------------------------------
    # Confirm / Cancel
    # ------------------------------------------------------------------

    def action_confirm(self):
        result = super().action_confirm()
        today = fields.Date.today()

        for order in self:
            if not order.partner_id.introducer_id:
                continue

            # Automated: new member confirmed qualifying order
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

            # Find matching rule and tier
            rules = order._get_active_referral_rules()
            order_divisions = order._get_order_divisions()
            rules = rules.filtered(lambda r: r.division in order_divisions)

            for rule in rules:
                tier = rule._get_matching_tier(order)
                if tier:
                    voucher = self.env['referral.voucher'].create({
                        'referrer_id': order.partner_id.introducer_id.id,
                        'new_member_id': order.partner_id.id,
                        'sale_id': order.id,
                        'referral_rule_id': rule.id,
                        'tier_id': tier.id,
                        'date': today,
                    })
                    order._notify_referrer_of_gift(
                        order.partner_id.introducer_id, order.partner_id,
                        order.date_order.date() if order.date_order else today,
                        voucher=voucher)
                    if tier.new_member_product_ids:
                        self.env['referral.member.voucher'].create({
                            'new_member_id': order.partner_id.id,
                            'sale_id': order.id,
                            'referral_rule_id': rule.id,
                            'tier_id': tier.id,
                            'date': today,
                        })
                    break  # one voucher set per order

        return result

    def _action_cancel(self):
        res = super()._action_cancel()
        for order in self:
            # --- Vouchers created from this order (new member's qualifying order) ---
            referrer_vouchers = self.env['referral.voucher'].search([('sale_id', '=', order.id)])
            if referrer_vouchers.filtered(lambda v: v.state == 'claimed'):
                raise UserError(_(
                    "Cannot cancel order %s: a referral voucher linked to this order has already been claimed."
                ) % order.name)
            referrer_vouchers.filtered(lambda v: v.state != 'cancelled').write({'state': 'cancelled'})

            # --- Member gift vouchers created from this qualifying order ---
            mv = self.env['referral.member.voucher'].search([('sale_id', '=', order.id)])

            if mv.filtered(lambda v: v.state == 'claimed'):
                probl = mv.filtered(lambda v: v.state == 'claimed')
                _logger.info(order)
                _logger.info([probl.id, probl.sale_id])

                raise UserError(_(
                    "Cannot cancel order %s: a member gift voucher from this order has already been claimed."
                ) % order.name)
            mv.filtered(lambda v: v.state != 'cancelled').write({'state': 'cancelled'})

            # --- Referrer vouchers redeemed on this order — reset to 'new' ---
            referrer_vouchers = self.env['referral.voucher'].search([
                ('referrer_sale_line_id.order_id', '=', order.id),
                ('state', '=', 'claimed'),
            ])
            referrer_vouchers.write({'state': 'new', 'referrer_sale_line_id': False})

            # --- Member gift vouchers redeemed on this order — reset to 'new' ---
            redeemed_mv = self.env['referral.member.voucher'].search([
                ('member_sale_line_id.order_id', '=', order.id),
                ('state', '=', 'claimed'),
            ])
            redeemed_mv.write({'state': 'new', 'member_sale_line_id': False})

            # Remove referral gift lines and cancel
            order.order_line.filtered(lambda l: l.am_line_type == 'referral_gift').unlink()

        return res
