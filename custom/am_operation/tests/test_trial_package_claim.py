# -*- coding: utf-8 -*-

from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install", "am_operation")
class TestTrialPackageClaim(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({
            "name": "Trial Claim Member",
            "customer_rank": 1,
        })
        cls.service_product = cls.env["product.product"].create({
            "name": "Existing Service Package",
            "am_type": "service",
            "package_qty": 1,
            "duration": 1,
            "duration_unit": "month",
        })
        cls.credit_product = cls.env["product.product"].create({
            "name": "Existing Credit Package",
            "am_type": "credit",
            "duration": 1,
            "duration_unit": "month",
        })
        cls.free_trial_template = cls.env["product.template"].create({
            "name": "Free Trial Template",
            "am_type": "service",
            "package_qty": 1,
            "duration": 1,
            "duration_unit": "week",
            "list_price": 0,
        })
        cls.paid_trial_template = cls.env["product.template"].create({
            "name": "Paid Trial Template",
            "am_type": "service",
            "package_qty": 1,
            "duration": 1,
            "duration_unit": "week",
            "list_price": 25,
        })

    def test_partner_with_zero_price_packages_can_claim_paid_trial(self):
        self.env["service.package"].create({
            "partner_id": self.partner.id,
            "product_id": self.service_product.id,
            "qty": 1,
            "purchased_qty": 1,
            "tendered_amount": 0,
        })
        package = self.paid_trial_template.claim_trial_package_for_partner(self.partner)

        self.assertTrue(package)
        self.assertEqual(package.tendered_amount, 25)

    def test_partner_with_priced_service_package_cannot_claim_paid_trial(self):
        self.env["service.package"].create({
            "partner_id": self.partner.id,
            "product_id": self.service_product.id,
            "qty": 1,
            "purchased_qty": 1,
            "tendered_amount": 10,
        })

        with self.assertRaises(ValidationError):
            self.paid_trial_template.claim_trial_package_for_partner(self.partner)

    def test_partner_with_priced_credit_package_cannot_claim_paid_trial(self):
        self.env["credit.package"].create({
            "partner_id": self.partner.id,
            "product_id": self.credit_product.id,
            "amount": 30,
            "original_amount": 30,
            "tendered_amount": 30,
        })

        with self.assertRaises(ValidationError):
            self.paid_trial_template.claim_trial_package_for_partner(self.partner)

    def test_same_trial_cannot_be_claimed_twice(self):
        self.free_trial_template.claim_trial_package_for_partner(self.partner)

        with self.assertRaises(ValidationError):
            self.free_trial_template.claim_trial_package_for_partner(self.partner)
