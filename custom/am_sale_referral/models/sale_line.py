# -*- coding: utf-8 -*-
from odoo import models, _

import logging

_logger = logging.getLogger(__name__)


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _get_referral_package_note(self):
        """Return the referral note for this line, or None if not applicable.

        Two paths are handled:

        1. Referrer redeeming a referral voucher:
           referral.voucher.referrer_sale_line_id == this line
           → "Created from Referral of {new_member_name}"

        2. New member redeeming a member gift voucher:
           referral.member.voucher.member_sale_line_id == this line
           → "Gift from referral gift from {referrer_name}"
        """
        self.ensure_one()
        if self.am_line_type != 'referral_gift':
            return None

        def _label(partner):
            """Partner name with its membership ID, e.g. 'PS Fitness Testing (TO108106)'."""
            if partner and partner.membership:
                return f"{partner.name} ({partner.membership})"
            return partner.name if partner else _("unknown")

        # Path 1 — referrer redemption
        referral_voucher = self.env['referral.voucher'].search(
            [('referrer_sale_line_id', '=', self.id)], limit=1
        )
        if referral_voucher:
            return _("Created from Referral of %s") % _label(referral_voucher.new_member_id)

        # Path 2 — new member deferred redemption
        member_voucher = self.env['referral.member.voucher'].search(
            [('member_sale_line_id', '=', self.id)], limit=1
        )
        if member_voucher:
            ref_voucher = self.env['referral.voucher'].search(
                [('new_member_id', '=', member_voucher.new_member_id.id),
                 ('sale_id', '=', member_voucher.sale_id.id)],
                limit=1,
            )
            referrer = ref_voucher.referrer_id if ref_voucher else False
            return _("Gift from referral gift from %s") % _label(referrer)

        return None

    # ------------------------------------------------------------------
    # Package creation overrides
    # ------------------------------------------------------------------

    def create_service_package(self):
        super().create_service_package()
        for line in self.filtered(
            lambda l: l.am_line_type == 'referral_gift'
            and l.product_id.am_type == 'service'
        ):
            note = line._get_referral_package_note()
            if not note:
                continue
            packages = self.env['service.package'].search(
                [('sale_line_id', '=', line.id)]
            )
            for pkg in packages:
                pkg.is_referral_gift = True
                pkg.note = note

    def create_credit_package(self):
        super().create_credit_package()
        for line in self.filtered(
            lambda l: l.am_line_type == 'referral_gift'
            and l.product_id.am_type == 'credit'
        ):
            note = line._get_referral_package_note()
            if not note:
                continue
            packages = self.env['credit.package'].search(
                [('sale_line_id', '=', line.id)]
            )
            for pkg in packages:
                pkg.is_referral_gift = True
                pkg.note = note
