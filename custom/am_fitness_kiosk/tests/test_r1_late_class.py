from datetime import timedelta

from odoo import fields
from odoo.tests.common import tagged

from .test_checkin_baseline import TestCheckinBaseline


@tagged("post_install", "-at_install")
class TestR1LateClass(TestCheckinBaseline):
    def _orchestrator(self, legacy=False):
        context = {
            "am_fitness_kiosk_company_id": self.branch.id,
            "am_fitness_kiosk_company_registry": self.branch.company_registry,
        }
        if legacy:
            context["_am_fitness_kiosk_legacy_response"] = True
        return self.env["member.checkin"].with_context(**context)

    def _create_class_booking(self, start_at):
        self.env["ir.config_parameter"].sudo().set_param(
            "am_fitness.max_active_bookings", "10"
        )
        if self.gym_package.expiry_date < start_at.date():
            self.gym_package.expiry_date = start_at.date() + timedelta(days=1)
        fitness_class = self.env["fitness.class"].create(
            {
                "name": "Kiosk R1 Boundary Class",
                "code": "KBB-R1-%s" % start_at.strftime("%Y%m%d%H%M%S%f"),
                "company_id": self.branch.id,
            }
        )
        studio = self.env["branch.studio"].create(
            {
                "name": "Kiosk R1 Boundary Studio",
                "company_id": self.branch.id,
                "spot_max": 4,
            }
        )
        schedule = self.env["class.schedule"].create(
            {
                "class_id": fitness_class.id,
                "studio_id": studio.id,
                "company_id": self.branch.id,
                "start_datetime": start_at,
                "end_datetime": start_at + timedelta(hours=1),
                "state": "completed",
                "class_period_type": "normal",
            }
        )
        return self.env["class.booking"].create(
            {
                "partner_id": self.member.id,
                "class_schedule_id": schedule.id,
                "company_id": self.branch.id,
                "state": "booked",
            }
        )

    def _effect_counts(self):
        domain = [("partner_id", "=", self.member.id)]
        return (
            self.env["gym.usage"].search_count(domain),
            self.env["package.usage"].search_count(domain),
            self.env["gym.entry.log"].search_count(domain),
        )

    def test_r1_uses_strict_greater_than_grace_boundary(self):
        start_at = fields.Datetime.from_string("2026-10-03 15:55:00")
        booking = self._create_class_booking(start_at)
        cases = (
            (start_at - timedelta(seconds=1), False, "before class"),
            (start_at, False, "at class start"),
            (start_at + timedelta(minutes=9, seconds=59), False, "9:59 late"),
            (start_at + timedelta(minutes=10), False, "exactly 10:00 late"),
            (
                start_at + timedelta(minutes=10, milliseconds=1),
                True,
                "10:00.001 late",
            ),
        )

        for scan_at, expected, label in cases:
            with self.subTest(label=label):
                self.assertEqual(
                    self._orchestrator()._is_r1_late(booking, scan_at), expected
                )

    def test_r1_compares_stored_utc_across_a_dst_transition(self):
        self.branch.partner_id.tz = "Australia/Sydney"
        # 01:55 AEST becomes 03:05 AEDT ten real minutes later on this date.
        start_at = fields.Datetime.from_string("2026-10-03 15:55:00")
        booking = self._create_class_booking(start_at)

        self.assertFalse(
            self._orchestrator()._is_r1_late(
                booking, fields.Datetime.from_string("2026-10-03 16:05:00")
            )
        )
        self.assertTrue(
            self._orchestrator()._is_r1_late(
                booking, fields.Datetime.from_string("2026-10-03 16:05:01")
            )
        )

    def test_exactly_ten_minutes_late_runs_the_canonical_class_effect(self):
        start_at = fields.Datetime.from_string("2026-10-03 15:55:00")
        scan_at = start_at + timedelta(minutes=10)
        booking = self._create_class_booking(start_at)
        package_qty = self.gym_package.qty

        result = self._orchestrator().submit_kiosk_scan(
            self.member,
            self.branch,
            request_id="624ce640-d3ff-463e-b260-becab88d4fa3",
            scan_at=scan_at,
        )
        checkin = self.env["member.checkin"].search(
            [("request_id", "=", "624ce640-d3ff-463e-b260-becab88d4fa3")]
        ).ensure_one()

        self.assertEqual(result["status"], "success")
        self.assertEqual(checkin.checkin_type, "class")
        self.assertEqual(checkin.result_code, "CLASS_CHECKIN_SUCCESS")
        self.assertEqual(checkin.first_scan_at, scan_at)
        self.assertTrue(checkin.completed_at)
        self.assertEqual(booking.state, "attended")
        self.assertTrue(booking.package_usage_id)
        self.assertEqual(self.gym_package.qty, package_qty - 1)

    def test_initial_gym_success_records_first_scan_and_completion(self):
        scan_at = fields.Datetime.now()

        result = self._orchestrator().submit_kiosk_scan(
            self.member,
            self.branch,
            request_id="991a331a-3651-4c40-9b1c-b7ddfb2fb8d2",
            scan_at=scan_at,
        )
        checkin = self.env["member.checkin"].search(
            [("request_id", "=", "991a331a-3651-4c40-9b1c-b7ddfb2fb8d2")]
        ).ensure_one()

        self.assertEqual(result["status"], "success")
        self.assertEqual(checkin.checkin_type, "gym")
        self.assertEqual(checkin.first_scan_at, scan_at)
        self.assertTrue(checkin.completed_at)

    def test_scan_one_millisecond_after_grace_is_blocked_end_to_end(self):
        start_at = fields.Datetime.from_string("2026-10-03 15:55:00")
        scan_at = start_at + timedelta(minutes=10, milliseconds=1)
        booking = self._create_class_booking(start_at)

        result = self._orchestrator().submit_kiosk_scan(
            self.member,
            self.branch,
            request_id="3bb943f0-649b-42f8-9d4f-2acb5438b844",
            scan_at=scan_at,
        )
        checkin = self.env["member.checkin"].search(
            [("request_id", "=", "3bb943f0-649b-42f8-9d4f-2acb5438b844")]
        ).ensure_one()

        self.assertEqual(result["status"], "blocked")
        self.assertEqual(checkin.r1_class_booking_id, booking)
        self.assertEqual(checkin.first_scan_at, scan_at)
        self.assertFalse(checkin.completed_at)
        self.assertEqual(booking.state, "booked")
        r1_alert = checkin.alert_ids.filtered(lambda alert: alert.code == "R1")
        self.assertEqual(len(r1_alert), 1)
        self.assertEqual(r1_alert.severity, "red")
        self.assertTrue(r1_alert.blocking)
        self.assertEqual(
            r1_alert.staff_message,
            "Member arrived too late for the booked class.",
        )
        self.assertEqual(r1_alert.source_res_id, booking.id)
        self.assertEqual(r1_alert.safe_details["class_start_at"],
                         fields.Datetime.to_string(booking.class_start_datetime))

    def test_dst_transition_blocks_through_the_full_scan_transaction(self):
        self.branch.partner_id.tz = "Australia/Sydney"
        start_at = fields.Datetime.from_string("2026-10-03 15:55:00")
        scan_at = fields.Datetime.from_string("2026-10-03 16:05:01")
        booking = self._create_class_booking(start_at)

        result = self._orchestrator().submit_kiosk_scan(
            self.member,
            self.branch,
            request_id="b51a750a-a6b3-45b2-955e-35d12a394768",
            scan_at=scan_at,
        )
        checkin = self.env["member.checkin"].search(
            [("request_id", "=", "b51a750a-a6b3-45b2-955e-35d12a394768")]
        ).ensure_one()

        self.assertEqual(result["status"], "blocked")
        self.assertEqual(checkin.r1_class_booking_id, booking)
        self.assertEqual(checkin.first_scan_at, scan_at)
        self.assertEqual(checkin.business_date, fields.Date.from_string("2026-10-04"))
        self.assertEqual(booking.state, "booked")

    def test_canonical_pending_class_wins_over_an_extended_stale_candidate(self):
        scan_at = fields.Datetime.now()
        stale_booking = self._create_class_booking(scan_at - timedelta(hours=3))
        current_booking = self._create_class_booking(scan_at + timedelta(minutes=5))

        result = self._orchestrator().submit_kiosk_scan(
            self.member,
            self.branch,
            request_id="f1ad3b12-8ce7-4ef2-9bed-658c99392bfa",
            scan_at=scan_at,
        )
        checkin = self.env["member.checkin"].search(
            [("request_id", "=", "f1ad3b12-8ce7-4ef2-9bed-658c99392bfa")]
        ).ensure_one()

        self.assertEqual(result["status"], "success")
        self.assertEqual(checkin.checkin_type, "class")
        self.assertEqual(current_booking.state, "attended")
        self.assertEqual(stale_booking.state, "booked")
        self.assertEqual(checkin.class_booking_ids, current_booking)
        self.assertFalse(checkin.r1_class_booking_id)

    def test_late_class_beyond_legacy_cutoff_blocks_before_every_effect(self):
        scan_at = fields.Datetime.now()
        booking = self._create_class_booking(scan_at - timedelta(minutes=20))
        package_qty = self.gym_package.qty
        effect_domain = [("partner_id", "=", self.member.id)]

        result = self._orchestrator().submit_kiosk_scan(
            self.member,
            self.branch,
            request_id="72f5d33d-d42f-44f5-9d70-aea20d539efa",
            scan_at=scan_at,
        )
        checkin = self.env["member.checkin"].search(
            [("request_id", "=", "72f5d33d-d42f-44f5-9d70-aea20d539efa")]
        ).ensure_one()

        self.assertEqual(
            result,
            {
                "checkin_id": checkin.checkin_uuid,
                "status": "blocked",
                "message": "Please contact the front desk for assistance.",
            },
        )
        self.assertEqual(checkin.state, "blocked")
        self.assertEqual(checkin.checkin_type, "class")
        self.assertEqual(checkin.result_code, "R1_CLASS_LATE")
        self.assertEqual(checkin.origin_block_code, "R1_CLASS_LATE")
        self.assertEqual(checkin.r1_class_booking_id, booking)
        self.assertEqual(checkin.first_scan_at, scan_at)
        self.assertFalse(checkin.completed_at)
        self.assertTrue(checkin.business_date)
        self.assertEqual(booking.state, "booked")
        self.assertFalse(booking.member_check_in_time)
        self.assertFalse(booking.package_usage_id)
        self.assertFalse(self.env["gym.usage"].search(effect_domain))
        self.assertFalse(self.env["package.usage"].search(effect_domain))
        self.assertFalse(self.env["gym.entry.log"].search(effect_domain))
        self.assertEqual(self.gym_package.qty, package_qty)

    def test_same_uuid_r1_retry_replays_without_creating_any_effect(self):
        request_id = "8928bef6-00fb-42d3-ac2b-aed4fe06352a"
        scan_at = fields.Datetime.now()
        booking = self._create_class_booking(scan_at - timedelta(minutes=20))
        before = self._effect_counts()

        first = self._orchestrator().submit_kiosk_scan(
            self.member, self.branch, request_id=request_id, scan_at=scan_at
        )
        after_first = self._effect_counts()
        replay = self._orchestrator().submit_kiosk_scan(
            self.member,
            self.branch,
            request_id=request_id,
            scan_at=scan_at + timedelta(minutes=1),
        )

        self.assertEqual(replay, first)
        self.assertEqual(after_first, before)
        self.assertEqual(self._effect_counts(), before)
        self.assertEqual(
            self.env["member.checkin"].search_count(
                [("request_id", "=", request_id)]
            ),
            1,
        )
        checkin = self.env["member.checkin"].search(
            [("request_id", "=", request_id)]
        ).ensure_one()
        self.assertEqual(
            len(checkin.alert_ids.filtered(lambda alert: alert.code == "R1")),
            1,
        )
        self.assertEqual(booking.state, "booked")

    def test_legacy_r1_response_uses_the_exact_assistance_message(self):
        self._create_class_booking(fields.Datetime.now() - timedelta(minutes=20))

        result = self.kiosk_model.action_check_in(
            self.member.membership,
            latitude=1.3521,
            longitude=103.8198,
            request_id="247c8b38-d623-4949-b040-0dab9bd84004",
        )

        self.assertEqual(
            result,
            {
                "success": False,
                "error": "Please contact the front desk for assistance.",
                "result": None,
            },
        )
