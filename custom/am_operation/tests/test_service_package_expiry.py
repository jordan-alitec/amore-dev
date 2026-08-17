# -*- coding: utf-8 -*-

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install", "am_operation")
class TestServicePackageExpiry(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({
            "name": "Expiry Guard Member",
            "customer_rank": 1,
        })
        cls.product = cls.env["product.product"].create({
            "name": "Expiry Guard Package",
            "am_type": "service",
            "package_qty": 1,
            "duration": 1,
            "duration_unit": "month",
        })

    def test_not_started_package_cannot_be_expired(self):
        package = self.env["service.package"].create({
            "partner_id": self.partner.id,
            "product_id": self.product.id,
            "qty": 1,
            "purchased_qty": 1,
            "origin_duration": 1,
            "duration_unit": "month",
        })

        with self.assertRaises(UserError):
            package.action_expire()

        package.invalidate_recordset(["state", "expiry_date"])
        self.assertEqual(package.state, "new")
        self.assertFalse(package.expiry_date)
