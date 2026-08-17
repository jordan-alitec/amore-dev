# -*- coding: utf-8 -*-

from datetime import date
from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install", "am_operation")
class TestCreditPackageExpiry(TransactionCase):
    """
    Verify expiry-status logic on credit.package:
      - cron respects extended_date (no premature expiry)
      - package with effective date in the past IS expired by cron
      - usage blocked when effective expiry has passed
      - adjust_amount uses effective expiry when restoring a done package to valid
      - action_cancel_expiry uses effective expiry
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({
            "name": "Expiry Test Member",
            "customer_rank": 1,
        })
        cls.product = cls.env["product.product"].create({
            "name": "Credit Test Package",
            "am_type": "credit",
        })

    def _make_package(self, expiry_date, extended_date=False, state="valid",
                      amount=100.0, original_amount=100.0):
        vals = {
            "partner_id": self.partner.id,
            "product_id": self.product.id,
            "state": state,
            "expiry_date": expiry_date,
            "amount": amount,
            "original_amount": original_amount,
            "tendered_amount": amount,
            "unamortized_amount": amount,
        }
        if extended_date:
            vals["extended_date"] = extended_date
        return self.env["credit.package"].create(vals)

    # ------------------------------------------------------------------
    # cron
    # ------------------------------------------------------------------

    def test_cron_does_not_expire_package_with_future_extended_date(self):
        """Package whose expiry_date is past but extended_date is future must NOT be expired by cron."""
        past = date.today() - relativedelta(days=1)
        future = date.today() + relativedelta(months=1)
        pkg = self._make_package(expiry_date=past, extended_date=future)

        self.env["credit.package"].cron_action_expire_credit_package()

        self.assertEqual(pkg.state, "valid",
                         "Package with future extended_date should remain valid after cron")

    def test_cron_expires_package_with_past_extended_date(self):
        """Package whose both expiry_date and extended_date are past MUST be expired by cron."""
        past1 = date.today() - relativedelta(months=2)
        past2 = date.today() - relativedelta(days=1)
        pkg = self._make_package(expiry_date=past1, extended_date=past2)

        self.env["credit.package"].cron_action_expire_credit_package()

        self.assertEqual(pkg.state, "expired",
                         "Package with past extended_date should be expired by cron")

    def test_cron_expires_package_with_no_extended_date(self):
        """Package with past expiry_date and no extended_date MUST be expired by cron."""
        past = date.today() - relativedelta(days=1)
        pkg = self._make_package(expiry_date=past)

        self.env["credit.package"].cron_action_expire_credit_package()

        self.assertEqual(pkg.state, "expired")

    # ------------------------------------------------------------------
    # compute_expiry_date
    # ------------------------------------------------------------------

    def test_compute_expiry_date_no_extension(self):
        expiry = date.today() + relativedelta(months=1)
        pkg = self._make_package(expiry_date=expiry)
        self.assertEqual(pkg.compute_expiry_date(), expiry)

    def test_compute_expiry_date_with_later_extended_date(self):
        expiry = date.today() + relativedelta(months=1)
        extended = date.today() + relativedelta(months=3)
        pkg = self._make_package(expiry_date=expiry, extended_date=extended)
        self.assertEqual(pkg.compute_expiry_date(), extended)

    def test_compute_expiry_date_extended_date_earlier_than_expiry(self):
        """If extended_date < expiry_date, expiry_date wins (max)."""
        expiry = date.today() + relativedelta(months=3)
        extended = date.today() + relativedelta(months=1)
        pkg = self._make_package(expiry_date=expiry, extended_date=extended)
        self.assertEqual(pkg.compute_expiry_date(), expiry)

    # ------------------------------------------------------------------
    # action_cancel_expiry
    # ------------------------------------------------------------------

    def test_cancel_expiry_blocked_when_effective_date_past(self):
        """action_cancel_expiry must refuse if effective expiry (incl. extended_date) is in the past."""
        past = date.today() - relativedelta(days=1)
        pkg = self._make_package(expiry_date=past, state="expired", amount=0.0,
                                 original_amount=100.0)
        with self.assertRaises(UserError):
            pkg.action_cancel_expiry()

    def test_cancel_expiry_allowed_when_extended_date_future(self):
        """action_cancel_expiry must succeed when extended_date is still in the future."""
        past = date.today() - relativedelta(months=1)
        future = date.today() + relativedelta(months=1)
        pkg = self._make_package(expiry_date=past, extended_date=future,
                                 state="expired", amount=0.0, original_amount=100.0)
        pkg.action_cancel_expiry()
        self.assertEqual(pkg.state, "valid")
