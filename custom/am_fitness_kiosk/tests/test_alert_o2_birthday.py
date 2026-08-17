from datetime import datetime

from odoo import fields
from odoo.tests.common import tagged

from .test_checkin_baseline import TestCheckinBaseline


@tagged("post_install", "-at_install")
class TestAlertO2Birthday(TestCheckinBaseline):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.checkin = cls.env["member.checkin"].create(
            {
                "partner_id": cls.member.id,
                "company_id": cls.branch.id,
                "checkin_time": fields.Datetime.now(),
                "first_scan_at": fields.Datetime.now(),
                "business_date": fields.Date.from_string("2026-07-15"),
            }
        )

    def test_o2_matches_only_branch_business_month_and_day(self):
        cases = (
            ("1990-07-14", False),
            ("1990-07-15", True),
            ("1990-07-16", False),
        )
        for birthdate, expected in cases:
            with self.subTest(birthdate=birthdate):
                self.member.birthdate = birthdate
                result = self.checkin._evaluate_o2_birthday()
                self.assertEqual(bool(result), expected)
                if result:
                    self.assertEqual(result["safe_details"], {"birthday_today": True})
                    self.assertNotIn("birthdate", repr(result).lower())

    def test_o2_uses_persisted_business_date_across_utc_midnight(self):
        self.checkin._write_lifecycle_values(
            {
                "first_scan_at": datetime(2026, 7, 15, 16, 30),
                "business_date": fields.Date.from_string("2026-07-16"),
            }
        )
        self.member.birthdate = "1990-07-16"

        result = self.checkin._evaluate_o2_birthday()

        self.assertEqual(result["code"], "O2")
        self.assertEqual(result["safe_details"], {"birthday_today": True})

    def test_o2_maps_february_29_to_28_only_in_non_leap_years(self):
        self.member.birthdate = "1992-02-29"
        cases = (
            ("2025-02-28", True),
            ("2025-03-01", False),
            ("2024-02-28", False),
            ("2024-02-29", True),
        )
        for business_date, expected in cases:
            with self.subTest(business_date=business_date):
                self.checkin._write_lifecycle_values(
                    {"business_date": business_date}
                )
                self.assertEqual(
                    bool(self.checkin._evaluate_o2_birthday()), expected
                )
