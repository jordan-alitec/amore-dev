from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests.common import TransactionCase, tagged


class _BrokenClassBooking:
    state = "booked"

    def __init__(self, at_datetime):
        self.class_start_datetime = at_datetime

    @property
    def class_schedule_id(self):
        raise RuntimeError("SENTINEL-CLASS-SECRET")


class _BrokenTrainerBooking:
    state = "book"
    member_checkin_time = True

    def __init__(self, at_datetime):
        self.datetime_start = at_datetime

    @property
    def trainer_id(self):
        raise RuntimeError("SENTINEL-TRAINER-SECRET")


@tagged("post_install", "-at_install", "kiosk_legacy_failures")
class TestLegacyKioskFailurePaths(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.member = cls.env["res.partner"].create(
            {
                "name": "Legacy Failure Member",
                "membership": "LEGACY-FAILURE-MEMBER",
                "customer_rank": 1,
            }
        )
        cls.now = fields.Datetime.from_string("2026-07-16 01:00:00")

    def test_auto_checkin_returns_stable_safe_error_when_processing_raises(self):
        kiosk = self.env["class.booking"]
        period = self.env["class.period"]
        checkin_model = self.env["member.checkin"]
        with patch.object(
            type(kiosk),
            "_check_location_distance",
            return_value={"is_valid": True, "distance": 1.0},
        ), patch.object(
            type(period),
            "now_period",
            return_value=(self.now, self.now + timedelta(hours=1)),
        ), patch.object(
            type(checkin_model),
            "submit_kiosk_scan",
            side_effect=RuntimeError("SENTINEL-CHECKIN-SECRET"),
        ):
            result = kiosk.auto_checkin_all_member_activities(
                self.member.membership, 1.0, 1.0
            )

        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Check-in could not be completed.")
        self.assertNotIn("SENTINEL", str(result))

    def test_class_projection_returns_stable_safe_warning_when_row_is_bad(self):
        kiosk = self.env["class.booking"]
        with patch.object(
            type(kiosk), "search", return_value=[_BrokenClassBooking(self.now)]
        ):
            result = kiosk._get_class_booking_details(
                self.member.id, self.now, self.now + timedelta(hours=1)
            )

        self.assertEqual(
            result["warnings"], ["A class booking could not be displayed."]
        )
        self.assertNotIn("SENTINEL", str(result))

    def test_service_projection_returns_stable_safe_warning_when_row_is_bad(self):
        kiosk = self.env["class.booking"]
        trainer_model = self.env["trainer.booking"]
        with patch.object(
            type(trainer_model),
            "search",
            return_value=[_BrokenTrainerBooking(self.now)],
        ):
            result = kiosk._get_pt_booking_details(
                self.member.id, self.now, self.now + timedelta(hours=1)
            )

        self.assertEqual(
            result["warnings"], ["A service booking could not be displayed."]
        )
        self.assertNotIn("SENTINEL", str(result))

    def test_numeric_partner_checkin_adapter_is_removed(self):
        self.assertFalse(
            hasattr(self.env["member.checkin"], "process_member_checkin")
        )
