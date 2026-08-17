# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import fields
from odoo.tests.common import tagged

from .common import AmUnitTestCase


@tagged("post_install", "-at_install", "am_unit_test")
class TestLockerFlows(AmUnitTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_b = cls.env["res.company"].create({"name": "Am Unit Test Locker B"})
        cls.partner = cls.env["res.partner"].create({"name": "Am Unit Test Locker Member"})

    def test_create_lockers_builds_grid(self):
        config = self.env["locker.branch.config"].create(
            {"company_id": self.env.company.id, "rows": 2, "columns": 2}
        )
        self.assertTrue(config.create_lockers())
        self.assertEqual(len(config.locker_ids), 4)
        self.assertEqual(config.locker_ids.mapped("name"), ["R1C1", "R1C2", "R2C1", "R2C2"])

    def test_partner_locker_count_and_warning_color(self):
        locker = self.env["branch.locker"].create(
            {
                "name": "Locker 101",
                "partner_id": self.partner.id,
                "expiry_date": fields.Date.today() + timedelta(days=10),
            }
        )
        self.partner.invalidate_recordset(["locker_count", "locker_status_color"])
        self.assertEqual(self.partner.locker_count, 1)
        self.assertEqual(self.partner.locker_status_color, "btn-danger")
        self.assertEqual(locker.state, "occupied")

    def test_action_open_update_wizard_blocks_wrong_branch(self):
        config = self.env["locker.branch.config"].create(
            {"company_id": self.company_b.id, "rows": 1, "columns": 1}
        )
        config.create_lockers()
        locker = config.locker_ids[:1]
        action = locker.action_open_update_wizard()
        self.assertEqual(action["tag"], "display_notification")
        self.assertIn("wrong branch", action["params"]["message"])
