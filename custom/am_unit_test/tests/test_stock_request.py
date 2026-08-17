# -*- coding: utf-8 -*-

from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import tagged

from .common import AmUnitTestCase


@tagged("post_install", "-at_install", "am_unit_test")
class TestStockRequestFlows(AmUnitTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_b = cls.env["res.company"].create({"name": "Am Unit Test Stock B"})
        cls.product = cls.env["product.template"].create(
            {
                "name": "Stock Request Product",
                "detailed_type": "product",
                "list_price": 10.0,
                "sale_ok": True,
                "purchase_ok": False,
            }
        ).product_variant_id

    def _make_request(self, same_company=False):
        vals = {
            "requesting_company_id": self.env.company.id,
            "source_company_id": self.env.company.id if same_company else self.company_b.id,
        }
        return self.env["stock.request"].create(vals)

    def test_request_same_company_is_rejected(self):
        with self.assertRaises(ValidationError):
            self._make_request(same_company=True)

    def test_action_request_requires_lines(self):
        request = self._make_request()
        with self.assertRaises(UserError):
            request.action_request()

    def test_action_request_transitions_state(self):
        request = self._make_request()
        self.env["stock.request.line"].create(
            {
                "request_id": request.id,
                "product_id": self.product.id,
                "qty_requested": 2,
            }
        )

        request.action_request()
        request.invalidate_recordset(["state"])
        self.assertEqual(request.state, "requested")

    def test_action_cancel_allows_requested_requests(self):
        request = self._make_request()
        self.env["stock.request.line"].create(
            {
                "request_id": request.id,
                "product_id": self.product.id,
                "qty_requested": 2,
            }
        )
        request.action_request()
        request.action_cancel()
        request.invalidate_recordset(["state"])
        self.assertEqual(request.state, "cancelled")
