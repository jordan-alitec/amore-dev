from datetime import timedelta

from odoo import fields
from odoo.tests.common import tagged

from .test_checkin_baseline import TestCheckinBaseline


@tagged("post_install", "-at_install")
class TestPackageBranchEligibility(TestCheckinBaseline):
    def _package_service(self):
        return self.env["service.package"]

    def _submit(self):
        return self.env["member.checkin"].with_context(
            am_fitness_kiosk_company_id=self.branch.id,
            am_fitness_kiosk_company_registry=self.branch.company_registry,
        ).submit_kiosk_scan(
            self.member,
            self.branch,
            request_id=None,
        )

    def _assert_no_gym_effects(self):
        domain = [("partner_id", "=", self.member.id)]
        self.assertFalse(self.env["gym.usage"].search(domain))
        self.assertFalse(self.env["package.usage"].search(domain))
        self.assertFalse(self.env["gym.entry.log"].search(domain))

    def test_package_branch_adapter_accepts_only_configured_or_unrestricted_branch(self):
        other_branch = self.env["res.company"].create(
            {"name": "Other Package Branch", "company_registry": "KPB-OTHER"}
        )

        self.assertTrue(self.gym_package._is_eligible_for_branch(self.branch))
        self.assertFalse(self.gym_package._is_eligible_for_branch(other_branch))

        self.gym_package.usage_branch_ids = [(5, 0, 0)]
        self.assertTrue(self.gym_package._is_eligible_for_branch(other_branch))

    def test_usable_package_keeps_existing_order_after_branch_filter(self):
        other_branch = self.env["res.company"].create(
            {"name": "Earlier Package Branch", "company_registry": "KPB-EARLY"}
        )
        today = fields.Date.today()
        branch_ineligible_package = self.env["service.package"].create(
            {
                "partner_id": self.member.id,
                "product_id": self.fitness_product.id,
                "state": "valid",
                "purchased_qty": 3,
                "qty": 3,
                "start_date": today - timedelta(days=1),
                "expiry_date": today + timedelta(days=1),
                "class_period_type": "normal",
                "usage_branch_ids": [(6, 0, other_branch.ids)],
            }
        )
        first_branch_eligible_package = self.env["service.package"].create(
            {
                "partner_id": self.member.id,
                "product_id": self.fitness_product.id,
                "state": "valid",
                "purchased_qty": 3,
                "qty": 3,
                "start_date": today - timedelta(days=1),
                "expiry_date": today + timedelta(days=10),
                "class_period_type": "normal",
                "usage_branch_ids": [(6, 0, self.branch.ids)],
            }
        )

        existing_order = self.member._get_eligible_gym_packages(
            booking_date=fields.Datetime.now(),
            company_id=False,
        )
        branch_eligible_order = existing_order.filtered(
            lambda candidate: candidate._is_eligible_for_branch(self.branch)
        )

        package = self._package_service()._get_usable_gym_package(
            self.member, self.branch, fields.Datetime.now()
        )

        self.assertGreaterEqual(len(branch_eligible_order), 2)
        self.assertEqual(existing_order[:1], branch_ineligible_package)
        self.assertEqual(branch_eligible_order[:1], first_branch_eligible_package)
        self.assertIn(self.gym_package, branch_eligible_order)
        self.assertEqual(package, branch_eligible_order[:1])

    def test_branch_ineligible_package_creates_no_gym_effects(self):
        other_branch = self.env["res.company"].create(
            {"name": "Invalid Kiosk Package Branch", "company_registry": "KPB-NO"}
        )
        self.gym_package.usage_branch_ids = [(6, 0, other_branch.ids)]

        result = self._submit()

        self.assertEqual(result["status"], "failed")
        self._assert_no_gym_effects()

    def test_status_unusable_package_creates_no_gym_effects(self):
        self.gym_package.state = "expired"

        package = self._package_service()._get_usable_gym_package(
            self.member, self.branch, fields.Datetime.now()
        )
        result = self._submit()

        self.assertFalse(package)
        self.assertEqual(result["status"], "failed")
        self._assert_no_gym_effects()
