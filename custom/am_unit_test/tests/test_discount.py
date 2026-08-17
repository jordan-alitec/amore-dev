# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import fields
from odoo.tests.common import tagged

from .common import AmUnitTestCase


@tagged("post_install", "-at_install", "am_unit_test")
class TestSaleDiscountFlows(AmUnitTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "Am Unit Test Discount"})
        cls.discount_product = cls.env["product.template"].create(
            {
                "name": "Discount Product",
                "detailed_type": "service",
                "list_price": 1.0,
                "sale_ok": True,
                "purchase_ok": False,
            }
        ).product_variant_id
        cls.env["ir.config_parameter"].sudo().set_param("sale.discount_product_id", cls.discount_product.id)

    def _make_product(self, name, division, detailed_type="service", price=100.0):
        return self.env["product.template"].create(
            {
                "name": name,
                "detailed_type": detailed_type,
                "list_price": price,
                "sale_ok": True,
                "purchase_ok": False,
                "division": division,
            }
        ).product_variant_id

    def _make_sale_order(self):
        return self.env["sale.order"].with_context(skip_am_pos_terminal_check=True).create(
            {"partner_id": self.partner.id}
        )

    def test_calculate_amount_category_uses_divisions(self):
        order = self._make_sale_order()
        wellness = self._make_product("Discount Wellness", "wellness", price=100.0)
        fitness = self._make_product("Discount Fitness", "fitness", price=80.0)
        product = self._make_product("Discount Product Item", "fitness", detailed_type="product", price=50.0)
        self.env["sale.order.line"].create(
            {"order_id": order.id, "product_id": wellness.id, "name": wellness.name, "product_uom_qty": 1, "price_unit": 100.0}
        )
        self.env["sale.order.line"].create(
            {"order_id": order.id, "product_id": fitness.id, "name": fitness.name, "product_uom_qty": 1, "price_unit": 80.0}
        )
        self.env["sale.order.line"].create(
            {"order_id": order.id, "product_id": product.id, "name": product.name, "product_uom_qty": 1, "price_unit": 50.0}
        )

        self.assertEqual(order._calculate_amount_category(), (100.0, 80.0, 0.0, 50.0))

    def test_get_applicable_discounts_discovers_order_category_and_item_rules(self):
        order = self._make_sale_order()
        wellness = self._make_product("Rule Wellness", "wellness", price=120.0)
        fitness = self._make_product("Rule Fitness", "fitness", price=80.0)
        product = self._make_product("Rule Product", "fitness", detailed_type="product", price=50.0)
        order_line = self.env["sale.order.line"].create(
            {"order_id": order.id, "product_id": wellness.id, "name": wellness.name, "product_uom_qty": 2, "price_unit": 120.0}
        )
        self.env["sale.order.line"].create(
            {"order_id": order.id, "product_id": fitness.id, "name": fitness.name, "product_uom_qty": 1, "price_unit": 80.0}
        )
        self.env["sale.order.line"].create(
            {"order_id": order.id, "product_id": product.id, "name": product.name, "product_uom_qty": 1, "price_unit": 50.0}
        )

        today = fields.Date.today()
        self.env["sale.order.discount.rule"].create(
            {
                "name": "Order Rule",
                "min_amount": 200.0,
                "start_date": today - timedelta(days=1),
                "end_date": today + timedelta(days=1),
                "discount_amount": 20.0,
            }
        )
        self.env["sale.category.discount.rule"].create(
            {
                "name": "Category Rule",
                "type": "wellness",
                "min_amount": 100.0,
                "start_date": today - timedelta(days=1),
                "end_date": today + timedelta(days=1),
                "discount_percent": 10.0,
            }
        )
        self.env["sale.line.discount.rule"].create(
            {
                "name": "Item Rule",
                "product_id": wellness.id,
                "min_qty": 1,
                "start_date": today - timedelta(days=1),
                "end_date": today + timedelta(days=1),
                "discount_percent": 15.0,
                "max_reward_product": 0,
                "max_reward_service": 0,
                "max_reward": 0,
            }
        )

        discounts = order.get_applicable_discounts()
        self.assertTrue(discounts["order"])
        self.assertTrue(discounts["category"])
        self.assertTrue(discounts["item"])

        action = order.button_line_discount()
        self.assertEqual(action["res_model"], "wiz.item.discount.select")
        self.assertEqual(action["target"], "new")
        self.assertEqual(action["view_mode"], "form")

        wizard_line = self.env["wiz.item.discount.select"].browse(action["res_id"]).line_ids[:1]
        self.assertTrue(wizard_line)

    def test_item_discount_wizard_computes_percent_amount(self):
        order = self._make_sale_order()
        product = self._make_product("Wizard Item", "wellness", price=100.0)
        sale_line = self.env["sale.order.line"].create(
            {"order_id": order.id, "product_id": product.id, "name": product.name, "product_uom_qty": 1, "price_unit": 100.0}
        )
        wiz = self.env["wiz.item.discount"].create(
            {
                "sale_id": order.id,
                "sale_line_id": sale_line.id,
                "discount_type": "percent",
                "discount_percent": 10.0,
            }
        )
        wiz._compute_discount_percent_amount()
        self.assertEqual(wiz.discount_percent_amount, 10.0)
