# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import fields
from odoo.tests.common import tagged

from .common import AmUnitTestCase


@tagged("post_install", "-at_install", "am_unit_test")
class TestReferralFlows(AmUnitTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.referrer = cls.env["res.partner"].create({"name": "Referral Referrer"})
        cls.new_member = cls.env["res.partner"].create(
            {"name": "Referral New Member", "introducer_id": cls.referrer.id}
        )
        cls.qualifying_product = cls.env["product.template"].create(
            {
                "name": "Referral Qualifying Product",
                "detailed_type": "service",
                "list_price": 100.0,
                "sale_ok": True,
                "purchase_ok": False,
                "division": "wellness",
            }
        ).product_variant_id
        cls.referrer_gift = cls.env["product.template"].create(
            {
                "name": "Referral Referrer Gift",
                "detailed_type": "service",
                "list_price": 1.0,
                "sale_ok": True,
                "purchase_ok": False,
            }
        ).product_variant_id
        cls.new_member_gift = cls.env["product.template"].create(
            {
                "name": "Referral New Member Gift",
                "detailed_type": "service",
                "list_price": 1.0,
                "sale_ok": True,
                "purchase_ok": False,
            }
        ).product_variant_id
        cls.rule = cls.env["referral.rule"].create(
            {
                "name": "Referral Wellness Rule",
                "division": "wellness",
                "rule_type": "by_value",
                "start_date": fields.Date.today() - timedelta(days=1),
                "end_date": fields.Date.today() + timedelta(days=1),
            }
        )
        cls.tier = cls.env["referral.rule.tier"].create(
            {
                "rule_id": cls.rule.id,
                "sequence": 10,
                "min_value": 50.0,
                "recipient": "both",
                "referrer_product_ids": [(6, 0, [cls.referrer_gift.id])],
                "new_member_product_ids": [(6, 0, [cls.new_member_gift.id])],
            }
        )

    def _make_order(self, partner):
        order = self.env["sale.order"].with_context(skip_am_pos_terminal_check=True).create(
            {"partner_id": partner.id}
        )
        self.env["sale.order.line"].create(
            {
                "order_id": order.id,
                "product_id": self.qualifying_product.id,
                "name": self.qualifying_product.name,
                "product_uom_qty": 1,
                "price_unit": 100.0,
            }
        )
        return order

    def test_partner_eligibility_marks_new_member(self):
        self.assertEqual(self.new_member._eligible_referred_gift(), "new_member")

    def test_confirm_creates_referral_vouchers(self):
        order = self._make_order(self.new_member)
        order.action_confirm()

        voucher = self.env["referral.voucher"].search([("sale_id", "=", order.id)], limit=1)
        member_voucher = self.env["referral.member.voucher"].search([("sale_id", "=", order.id)], limit=1)
        self.assertTrue(voucher)
        self.assertTrue(member_voucher)
        self.assertEqual(voucher.referrer_id, self.referrer)
        self.assertEqual(voucher.tier_id, self.tier)
        self.assertEqual(member_voucher.tier_id, self.tier)
        self.referrer.invalidate_recordset(["has_referral_voucher"])
        self.assertTrue(self.referrer.has_referral_voucher)

    def test_redeem_member_gift_voucher_claims_voucher(self):
        sale_order = self._make_order(self.new_member)
        voucher = self.env["referral.member.voucher"].create(
            {
                "new_member_id": self.new_member.id,
                "sale_id": sale_order.id,
                "referral_rule_id": self.rule.id,
                "tier_id": self.tier.id,
                "date": fields.Date.today(),
            }
        )

        action = sale_order.button_redeem_member_gift_voucher()
        self.assertIsNone(action)
        self.assertTrue(sale_order.order_line.filtered(lambda l: l.am_line_type == "referral_gift"))
        voucher.invalidate_recordset(["state", "member_sale_line_id"])
        self.assertEqual(voucher.state, "claimed")
        self.assertTrue(voucher.member_sale_line_id)
