# -*- coding: utf-8 -*-

from datetime import date, timedelta

from odoo import fields
from odoo.tests.common import tagged

from .common import AmUnitTestCase


@tagged("post_install", "-at_install", "am_unit_test")
class TestLoyaltyFlows(AmUnitTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "Am Unit Test Loyalty"})
        cls.product = cls.env["product.template"].create(
            {
                "name": "Loyalty Redemption Product",
                "detailed_type": "service",
                "list_price": 1.0,
                "sale_ok": True,
                "purchase_ok": False,
            }
        ).product_variant_id
        cls.env["ir.config_parameter"].sudo().set_param("sale.loyalty_use_id", cls.product.id)
        cls.env["ir.config_parameter"].sudo().set_param("sale.loyalty_conversion_rate", 10)

    def _create_loyalty_bucket(self, points, expiry_delta_days):
        today = fields.Date.today()
        return self.env["amore.loyalty"].create(
            {
                "partner_id": self.partner.id,
                "date": today,
                "expiry_date": today + timedelta(days=expiry_delta_days),
                "point": points,
                "balance": points,
                "state": "active",
            }
        )

    def test_partner_loyalty_computes_total_reserved_and_expiring_points(self):
        self._create_loyalty_bucket(40, 10)
        self._create_loyalty_bucket(60, 400)
        sale_order = self.env["sale.order"].with_context(skip_am_pos_terminal_check=True).create(
            {"partner_id": self.partner.id}
        )
        sale_line = self.env["sale.order.line"].create(
            {
                "order_id": sale_order.id,
                "product_id": self.product.id,
                "name": "Redeem",
                "product_uom_qty": 1,
                "price_unit": -1.0,
                "am_line_type": "loyalty_redemption",
            }
        )
        self.env["sale.line.loyalty"].create(
            {
                "sale_line_id": sale_line.id,
                "loyalty_id": self.env["amore.loyalty"].search([("partner_id", "=", self.partner.id)], limit=1).id,
                "point_used": 15,
            }
        )

        self.partner.invalidate_recordset(["loyalty_point", "reserved_loyalty_point", "loyalty_expiring"])
        self.assertEqual(self.partner.loyalty_point, 100)
        self.assertEqual(self.partner.loyalty_expiring, 40)
        self.assertEqual(self.partner.reserved_loyalty_point, 15)

    def test_consume_loyalty_allocates_fifo(self):
        first = self._create_loyalty_bucket(40, 10)
        second = self._create_loyalty_bucket(50, 20)

        result = self.partner._consume_loyalty(60)
        self.assertEqual(sum(points for _, points in result), 60)
        self.assertEqual(result[0][0], first.id)
        self.assertEqual(result[0][1], 40)
        self.assertEqual(result[1][0], second.id)
        self.assertEqual(result[1][1], 20)

    def test_action_use_loyalty_opens_wizard(self):
        self._create_loyalty_bucket(50, 20)
        sale_order = self.env["sale.order"].with_context(skip_am_pos_terminal_check=True).create(
            {"partner_id": self.partner.id}
        )
        action = sale_order.action_use_loyalty()
        self.assertEqual(action["res_model"], "wiz.use.loyalty")
        self.assertEqual(action["target"], "new")
