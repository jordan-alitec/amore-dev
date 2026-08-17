# -*- coding: utf-8 -*-

from odoo.tests.common import tagged

from .common import AmUnitTestCase


@tagged("post_install", "-at_install", "am_unit_test")
class TestPackageConversionTopUp(AmUnitTestCase):
    """
    Tests for the wellness top-up package conversion flow.

    Scenario
    --------
    A member holds a credit package (tendered=3000, remaining balance=28, discount=10%).
    The sale order has one service package line at S$90, plus a top-up conversion staged
    via package.conversion.simulator.

    Expected outcome after action_check_conversion_valid()
    ------------------------------------------------------
    * A discount line of -9 is added  (10% × S$90 from the credit package discount)
    * applied_credit_converted_amount = 28
    * net_payable_untaxed = 90 - 9 - 28 = 53  (before GST)

    Regression (double-count bug)
    -----------------------------
    _get_conversion_amount_taxed() was summing both:
      - top_up_add (28, from the package.conversion record created by action_convert_package)
      - applied_credit_converted_amount (28, set by check_for_top_up_conversion)
    → 56 × 1.09 = 61.04  (wrong)
    After the fix it must return 28 × 1.09 = 30.52.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        # ── Member ──────────────────────────────────────────────────────────
        cls.partner = cls.env["res.partner"].create({
            "name": "Test Member Top Up Conversion",
            "customer_rank": 1,
        })

        # ── Discount product (registered via system parameter) ───────────────
        cls.discount_product = cls.env["product.template"].create({
            "name": "Discount Product (pkg conversion test)",
            "detailed_type": "service",
            "list_price": 0.0,
            "sale_ok": True,
            "purchase_ok": False,
        }).product_variant_id
        cls.env["ir.config_parameter"].sudo().set_param(
            "sale.discount_product_id", cls.discount_product.id
        )

        # ── Credit package product ───────────────────────────────────────────
        cls.credit_product = cls.env["product.template"].create({
            "name": "Demo Credit Package Product",
            "detailed_type": "service",
            "am_type": "credit",
            "division": "wellness",
            "list_price": 0.0,
            "sale_ok": True,
            "purchase_ok": False,
        }).product_variant_id

        # ── Service package product (qty=1, price=90) ────────────────────────
        cls.service_product = cls.env["product.template"].create({
            "name": "Demo Service Package Product",
            "detailed_type": "service",
            "am_type": "service",
            "division": "wellness",
            "package_qty": 1,
            "list_price": 90.0,
            "sale_ok": True,
            "purchase_ok": False,
        }).product_variant_id

        # ── GST 9% ───────────────────────────────────────────────────────────
        cls.tax = cls.env["account.tax"].create({
            "name": "GST 9% (pkg conversion test)",
            "amount": 9.0,
            "type_tax_use": "sale",
        })

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _make_credit_package(self, amount=28.0, tendered_amount=3000.0, package_discount=10.0):
        """Create a credit package for the test member."""
        return self.env["credit.package"].create({
            "partner_id": self.partner.id,
            "product_id": self.credit_product.id,
            "tendered_amount": tendered_amount,
            "amount": amount,
            "package_discount": package_discount,
            "state": "valid",
        })

    def _make_sale_order_with_service_line(self, service_price=90.0):
        """Create a wellness sale order with one service line at the given price."""
        order = (
            self.env["sale.order"]
            .with_context(skip_am_pos_terminal_check=True)
            .create({
                "partner_id": self.partner.id,
                "division": "wellness",
                "use_conversion": True,
            })
        )
        self.env["sale.order.line"].create({
            "order_id": order.id,
            "product_id": self.service_product.id,
            "name": self.service_product.name,
            "product_uom_qty": 1,
            "price_unit": service_price,
            "tax_id": [(4, self.tax.id)],
        })
        return order

    def _add_top_up_simulator(self, order, cp):
        """Attach a top-up package.conversion.simulator to the order."""
        return self.env["package.conversion.simulator"].create({
            "sale_id": order.id,
            "credit_package_id": cp.id,
            "package": cp.id,
            "product_id": self.credit_product.id,
            "converted_amount": cp.amount,
            "to_use_with": "service",
            "is_top_up": True,
        })

    # ── Tests ─────────────────────────────────────────────────────────────────

    def test_top_up_conversion_applies_discount_and_correct_net_payable(self):
        """
        After action_check_conversion_valid() for a top-up conversion:
          * discount line = -9  (10% of S$90)
          * applied_credit_converted_amount = 28
          * net_payable_untaxed = 90 - 9 - 28 = 53
        """
        cp = self._make_credit_package(amount=28.0, package_discount=10.0)
        order = self._make_sale_order_with_service_line(service_price=90.0)
        self._add_top_up_simulator(order, cp)

        order.action_check_conversion_valid()

        # 1. Discount line of -9 added (10% of 90)
        discount_lines = order.order_line.filtered(lambda l: l.price_unit < 0)
        self.assertEqual(len(discount_lines), 1,
                         "Expected exactly one discount line after top-up conversion")
        self.assertAlmostEqual(
            discount_lines.price_unit, -9.0, places=2,
            msg="Discount line should be -9 (10% of S$90)"
        )

        # 2. Conversion amounts
        self.assertAlmostEqual(
            order.applied_credit_converted_amount, 28.0, places=2,
            msg="applied_credit_converted_amount should equal the credit package balance (28)"
        )
        self.assertAlmostEqual(
            order.applied_service_converted_amount, 0.0, places=2,
            msg="applied_service_converted_amount should be 0 for a top-up conversion"
        )

        # 3. Net payable before GST = 90 - 9 - 28 = 53
        self.assertAlmostEqual(
            order.net_payable_untaxed, 53.0, places=2,
            msg="net_payable_untaxed should be 90 - 9 (discount) - 28 (conversion) = 53"
        )

