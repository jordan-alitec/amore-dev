# -*- coding: utf-8 -*-

from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install", "am_master")
class TestMemberStatus(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.owner = cls.env["res.partner"].create({
            "name": "Membership Owner",
            "customer_rank": 1,
        })
        cls.shared_partner = cls.env["res.partner"].create({
            "name": "Shared Membership Partner",
            "customer_rank": 1,
        })
        cls.service_product = cls.env["product.product"].create({
            "name": "Member Service Package",
            "am_type": "service",
            "package_qty": 1,
            "duration": 1,
            "duration_unit": "month",
        })
        cls.credit_product = cls.env["product.product"].create({
            "name": "Member Credit Package",
            "am_type": "credit",
            "duration": 1,
            "duration_unit": "month",
        })

    def _create_service_package(self, partner, tendered_amount, shared_partner=None):
        vals = {
            "partner_id": partner.id,
            "product_id": self.service_product.id,
            "qty": 1,
            "purchased_qty": 1,
            "tendered_amount": tendered_amount,
        }
        if shared_partner:
            vals["shared_partner_ids"] = [(6, 0, [shared_partner.id])]
        return self.env["service.package"].create(vals)

    def _create_credit_package(self, partner, tendered_amount, shared_partner=None):
        vals = {
            "partner_id": partner.id,
            "product_id": self.credit_product.id,
            "amount": tendered_amount,
            "original_amount": tendered_amount,
            "tendered_amount": tendered_amount,
        }
        if shared_partner:
            vals["shared_partner_ids"] = [(6, 0, [shared_partner.id])]
        return self.env["credit.package"].create(vals)

    def test_zero_price_service_package_does_not_make_member(self):
        self._create_service_package(self.owner, 0)
        self.owner.invalidate_recordset(["is_member"])
        self.assertFalse(self.owner.is_member)
        self.assertNotIn(self.owner, self.env["res.partner"].search([("is_member", "=", True)]))

    def test_zero_price_credit_package_does_not_make_member(self):
        self._create_credit_package(self.owner, 0)
        self.owner.invalidate_recordset(["is_member"])
        self.assertFalse(self.owner.is_member)
        self.assertNotIn(self.owner, self.env["res.partner"].search([("is_member", "=", True)]))

    def test_priced_service_package_makes_member(self):
        self._create_service_package(self.owner, 88)
        self.owner.invalidate_recordset(["is_member"])
        self.assertTrue(self.owner.is_member)
        self.assertIn(self.owner, self.env["res.partner"].search([("is_member", "=", True)]))

    def test_priced_credit_package_makes_member(self):
        self._create_credit_package(self.owner, 128)
        self.owner.invalidate_recordset(["is_member"])
        self.assertTrue(self.owner.is_member)
        self.assertIn(self.owner, self.env["res.partner"].search([("is_member", "=", True)]))

    def test_shared_priced_package_makes_shared_partner_member(self):
        self._create_service_package(self.owner, 120, shared_partner=self.shared_partner)
        self.shared_partner.invalidate_recordset(["is_member"])
        self.assertTrue(self.shared_partner.is_member)

    def test_shared_zero_price_package_does_not_make_shared_partner_member(self):
        self._create_service_package(self.owner, 0, shared_partner=self.shared_partner)
        self.shared_partner.invalidate_recordset(["is_member"])
        self.assertFalse(self.shared_partner.is_member)
