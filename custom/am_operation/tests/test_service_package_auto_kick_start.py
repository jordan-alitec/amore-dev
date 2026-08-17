# -*- coding: utf-8 -*-

from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install", "am_operation")
class TestServicePackageAutoKickStart(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()
        cls.partner = cls.env["res.partner"].create({
            "name": "Auto Kick Start Member",
            "customer_rank": 1,
        })
        cls.fitness_product = cls.env["product.product"].create({
            "name": "Auto Kick Start Fitness Package",
            "am_type": "service",
            "division": "fitness",
            "package_qty": 10,
            "duration": 1,
            "duration_unit": "month",
        })
        cls.trial_product = cls.env["product.product"].create({
            "name": "Auto Kick Start Trial Package",
            "am_type": "service",
            "division": "fitness",
            "is_trial": True,
            "package_qty": 1,
            "duration": 1,
            "duration_unit": "week",
        })
        cls.wellness_product = cls.env["product.product"].create({
            "name": "Auto Kick Start Wellness Package",
            "am_type": "service",
            "division": "wellness",
            "package_qty": 1,
            "duration": 1,
            "duration_unit": "month",
        })

    def _create_package(self, partner=None, product=None, **extra_vals):
        product = product or self.fitness_product
        vals = {
            "partner_id": (partner or self.partner).id,
            "product_id": product.id,
            "qty": product.package_qty or 1,
            "purchased_qty": product.package_qty or 1,
            "purchase_date": self.today - relativedelta(months=1),
            "origin_duration": product.duration,
            "duration_unit": product.duration_unit,
        }
        vals.update(extra_vals)
        return self.env["service.package"].create(vals)

    def _run_auto_kick_start(self):
        return self.env["service.package"].with_context(
            am_auto_kick_start_partner_ids=[self.partner.id],
        ).cron_auto_kick_start_fitness_packages()

    def test_first_fitness_package_starts_after_one_month_from_purchase(self):
        package = self._create_package()

        started = self._run_auto_kick_start()

        self.assertEqual(started, 1)
        self.assertEqual(package.state, "valid")
        self.assertEqual(package.start_date, self.today)
        self.assertTrue(package.expiry_date)

    def test_first_fitness_package_waits_until_one_month_after_purchase(self):
        package = self._create_package(purchase_date=self.today - relativedelta(days=29))

        started = self._run_auto_kick_start()

        self.assertEqual(started, 0)
        self.assertEqual(package.state, "new")
        self.assertFalse(package.start_date)

    def test_active_fitness_package_blocks_next_package(self):
        active = self._create_package(
            purchase_date=self.today - relativedelta(months=2),
            start_date=self.today - relativedelta(days=10),
            expiry_date=self.today + relativedelta(days=20),
            state="valid",
        )
        next_package = self._create_package(purchase_date=self.today - relativedelta(months=1))

        started = self._run_auto_kick_start()

        self.assertEqual(started, 0)
        self.assertEqual(active.state, "valid")
        self.assertEqual(next_package.state, "new")

    def test_new_package_starts_one_month_after_previous_coverage_ends(self):
        self._create_package(
            purchase_date=self.today - relativedelta(months=4),
            start_date=self.today - relativedelta(months=3),
            expiry_date=self.today - relativedelta(months=1),
            state="expired",
        )
        next_package = self._create_package(purchase_date=self.today - relativedelta(months=2))

        started = self._run_auto_kick_start()

        self.assertEqual(started, 1)
        self.assertEqual(next_package.state, "valid")

    def test_stale_valid_package_does_not_block_auto_start_after_expiry_gap(self):
        self._create_package(
            purchase_date=self.today - relativedelta(months=4),
            start_date=self.today - relativedelta(months=3),
            expiry_date=self.today - relativedelta(months=1),
            state="valid",
        )
        next_package = self._create_package(purchase_date=self.today - relativedelta(months=2))

        started = self._run_auto_kick_start()

        self.assertEqual(started, 1)
        self.assertEqual(next_package.state, "valid")

    def test_only_oldest_new_fitness_package_starts(self):
        older = self._create_package(purchase_date=self.today - relativedelta(months=2))
        newer = self._create_package(purchase_date=self.today - relativedelta(months=1))

        started = self._run_auto_kick_start()

        self.assertEqual(started, 1)
        self.assertEqual(older.state, "valid")
        self.assertEqual(newer.state, "new")

    def test_trial_fitness_package_is_included(self):
        package = self._create_package(product=self.trial_product)

        started = self._run_auto_kick_start()

        self.assertEqual(started, 1)
        self.assertEqual(package.state, "valid")

    def test_wellness_package_is_not_auto_started(self):
        package = self._create_package(product=self.wellness_product)

        started = self._run_auto_kick_start()

        self.assertEqual(started, 0)
        self.assertEqual(package.state, "new")
