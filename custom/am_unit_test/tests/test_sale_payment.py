# -*- coding: utf-8 -*-

from odoo.exceptions import UserError
from odoo.tests.common import tagged

from .common import AmUnitTestCase


@tagged("post_install", "-at_install", "am_unit_test")
class TestSalePaymentWizards(AmUnitTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "Am Unit Test Customer"})
        cls.deposit_product = cls.env["product.template"].create(
            {
                "name": "Deposit Product",
                "detailed_type": "service",
                "list_price": 50.0,
                "sale_ok": True,
                "purchase_ok": False,
            }
        ).product_variant_id

    def _make_sale_order(self):
        return self.env["sale.order"].with_context(skip_am_pos_terminal_check=True).create(
            {"partner_id": self.partner.id}
        )

    def test_button_pay_deposit_opens_wizard(self):
        sale_order = self._make_sale_order()
        action = sale_order.button_pay_deposit()
        self.assertEqual(action["res_model"], "wiz.pay.deposit")
        self.assertEqual(action["target"], "new")

    def test_pay_deposit_requires_amount(self):
        sale_order = self._make_sale_order()
        wiz = self.env["wiz.pay.deposit"].create({"sale_order_id": sale_order.id})
        with self.assertRaises(UserError):
            wiz.action_confirm()

    def test_pay_deposit_creates_locked_sale_line(self):
        sale_order = self._make_sale_order()
        self.env["ir.config_parameter"].sudo().set_param("am.deposit.product", self.deposit_product.id)
        wiz = self.env["wiz.pay.deposit"].create(
            {"sale_order_id": sale_order.id, "amount": 25.0}
        )

        self.assertTrue(wiz.action_confirm())
        deposit_line = sale_order.order_line.filtered(lambda l: l.am_line_type == "deposit_paid")
        self.assertEqual(len(deposit_line), 1)
        self.assertEqual(deposit_line.product_id, self.deposit_product)
        self.assertEqual(deposit_line.price_unit, 25.0)
        self.assertTrue(deposit_line.line_locked)

    def test_sale_payment_wizard_computes_amounts_and_rejects_mismatch(self):
        wiz = self.env["wiz.sale.payment"].create({"amount": 100.0, "currency_id": self.env.company.currency_id.id})
        wiz.line_ids = [
            (0, 0, {"amount": 30.0}),
            (0, 0, {"amount": 20.0}),
        ]
        wiz._compute_amount()

        self.assertEqual(wiz.amount_paid, 50.0)
        self.assertEqual(wiz.remaining_amount, 50.0)
        with self.assertRaises(UserError):
            wiz.action_confirm()

    def test_invoice_payment_wizard_rejects_insufficient_amount(self):
        wiz = self.env["wiz.invoice.payment"].create({"amount": 80.0, "currency_id": self.env.company.currency_id.id})
        wiz.line_ids = [
            (0, 0, {"amount": 30.0}),
        ]
        wiz._compute_amount()

        self.assertEqual(wiz.amount_paid, 30.0)
        self.assertEqual(wiz.remaining_amount, 50.0)
        with self.assertRaises(UserError):
            wiz.action_confirm()
