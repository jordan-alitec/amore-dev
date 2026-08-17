from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import tagged

from .test_checkin_baseline import TestCheckinBaseline


@tagged("post_install", "-at_install")
class TestCheckinOrchestrator(TestCheckinBaseline):
    """Prove the extracted orchestrator preserves the legacy domain effects."""

    def _submit_direct(self, member=None, scan_at=None):
        result = self.env["member.checkin"].with_context(
            am_fitness_kiosk_company_id=self.branch.id,
            am_fitness_kiosk_company_registry=self.branch.company_registry,
        ).submit_kiosk_scan(
            member or self.member,
            self.branch,
            request_id=None,
            scan_at=scan_at,
        )
        checkin = self.env["member.checkin"].search(
            [("partner_id", "=", (member or self.member).id)],
            order="id desc",
            limit=1,
        )
        return result, checkin

    def _check_in(self):
        result, checkin = self._submit_direct()
        self.assertEqual(
            result,
            {
                "checkin_id": checkin.checkin_uuid,
                "status": "success",
                "message": "Check-in successful.",
            },
        )
        return checkin

    def _assert_success_lifecycle(self, checkin, checkin_type, result_code):
        self.assertEqual(checkin.state, "success")
        self.assertEqual(checkin.checkin_type, checkin_type)
        self.assertEqual(checkin.result_code, result_code)
        self.assertTrue(checkin.business_date)
        self.assertTrue(checkin.completed_at)

    def test_class_checkin_captures_canonical_attendance_and_package_effects(self):
        super().test_class_checkin_captures_canonical_attendance_and_package_effects()
        self._assert_success_lifecycle(
            self.env["member.checkin"].search([], order="id desc", limit=1),
            "class",
            "CLASS_CHECKIN_SUCCESS",
        )

    def test_gym_checkin_captures_usage_entry_log_and_package_effects(self):
        super().test_gym_checkin_captures_usage_entry_log_and_package_effects()
        self._assert_success_lifecycle(
            self.env["member.checkin"].search([], order="id desc", limit=1),
            "gym",
            "GYM_CHECKIN_SUCCESS",
        )

    def test_one_scan_processes_all_eligible_class_bookings(self):
        super().test_one_scan_processes_all_eligible_class_bookings()
        self._assert_success_lifecycle(
            self.env["member.checkin"].search([], order="id desc", limit=1),
            "class",
            "CLASS_CHECKIN_SUCCESS",
        )

    def test_context_keeps_all_eligible_classes_and_identifies_earliest_pending(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "am_fitness.max_active_bookings", "10"
        )
        fitness_class = self.env["fitness.class"].create(
            {
                "name": "Kiosk Deterministic Context Class",
                "code": "KBB-CONTEXT",
                "company_id": self.branch.id,
            }
        )
        studio = self.env["branch.studio"].create(
            {
                "name": "Kiosk Deterministic Context Studio",
                "company_id": self.branch.id,
                "spot_max": 4,
            }
        )
        now = fields.Datetime.now()
        bookings = self.env["class.booking"]
        for start_minutes in (90, 30):
            schedule = self.env["class.schedule"].create(
                {
                    "class_id": fitness_class.id,
                    "studio_id": studio.id,
                    "company_id": self.branch.id,
                    "start_datetime": now + timedelta(minutes=start_minutes),
                    "end_datetime": now + timedelta(minutes=start_minutes + 30),
                    "state": "completed",
                    "class_period_type": "normal",
                }
            )
            bookings |= self.env["class.booking"].create(
                {
                    "partner_id": self.member.id,
                    "class_schedule_id": schedule.id,
                    "company_id": self.branch.id,
                    "state": "booked",
                }
            )

        context = self.env["member.checkin"].with_context(
            am_fitness_kiosk_company_id=self.branch.id,
            am_fitness_kiosk_company_registry=self.branch.company_registry,
        )._resolve_checkin_context(self.member, self.branch, now)

        self.assertEqual(
            set(context["eligible_class_bookings"].ids), set(bookings.ids)
        )
        expected_earliest = bookings.sorted(
            key=lambda booking: (booking.class_start_datetime, booking.id)
        )[0]
        self.assertEqual(context["earliest_pending_class_booking"], expected_earliest)

    def test_pt_checkin_preserves_booking_and_package_effects(self):
        pt_product = self.env["product.product"].create(
            {
                "name": "Kiosk Orchestrator PT Package",
                "detailed_type": "service",
                "am_type": "service",
                "division": "pt",
                "package_qty": 3,
                "qty_unit": "entry",
                "required_fitness_package": False,
            }
        )
        today = fields.Date.today()
        pt_package = self.env["service.package"].create(
            {
                "partner_id": self.member.id,
                "product_id": pt_product.id,
                "state": "valid",
                "purchased_qty": 3,
                "qty": 3,
                "start_date": today - timedelta(days=1),
                "expiry_date": today + timedelta(days=30),
            }
        )
        trainer = self.env["hr.employee"].create(
            {
                "name": "Kiosk Orchestrator Trainer",
                "company_id": self.branch.id,
                "trainer_booking": True,
            }
        )
        start = fields.Datetime.now() + timedelta(minutes=30)
        booking = self.env["trainer.booking"].with_company(self.branch).create(
            {
                "partner_id": self.member.id,
                "trainer_id": trainer.id,
                "datetime_start": start,
                "datetime_end": start + timedelta(hours=1),
                "company_id": self.branch.id,
                "state": "book",
            }
        )

        member_checkin = self._check_in()

        usage = self.env["package.usage"].search(
            [("pt_booking_id", "=", booking.id)], limit=1
        )
        self.assertEqual(booking.state, "checked_in")
        self.assertTrue(booking.member_checkin_time)
        self.assertTrue(usage)
        self.assertEqual(usage.state, "used")
        self.assertEqual(usage.service_package_id, pt_package)
        self.assertEqual(pt_package.qty, 2)
        self.assertEqual(member_checkin.trainer_booking_ids, booking)
        self.assertEqual(member_checkin.package_usage_ids, usage)
        self._assert_success_lifecycle(
            member_checkin, "pt", "PT_CHECKIN_SUCCESS"
        )

    def test_direct_response_is_exact_and_privacy_safe(self):
        result, checkin = self._submit_direct()

        self.assertEqual(set(result), {"checkin_id", "status", "message"})
        self.assertEqual(result["checkin_id"], checkin.checkin_uuid)
        self.assertEqual(result["status"], "success")
        for forbidden_key in (
            "member_name",
            "membership_id",
            "partner_id",
            "result",
            "request_id",
            "result_code",
        ):
            self.assertNotIn(forbidden_key, result)

    def test_legacy_partner_wrapper_preserves_existing_response_shape(self):
        result = self.kiosk_model.action_check_in(
            self.member.membership,
            latitude=1.3521,
            longitude=103.8198,
        )

        self.assertEqual(set(result), {"success", "result"})
        self.assertTrue(result["success"])
        self.assertEqual(result["result"]["member_name"], self.member.name)
        self.assertEqual(
            result["result"]["membership_id"], self.member.membership
        )
        self.assertEqual(result["result"]["partner_id"], self.member.id)

    def test_business_date_uses_branch_timezone(self):
        self.branch.partner_id.tz = "Asia/Singapore"
        scan_at = fields.Datetime.from_string("2026-07-15 16:30:00")

        _result, checkin = self._submit_direct(scan_at=scan_at)

        self.assertEqual(
            checkin.business_date, fields.Date.from_string("2026-07-16")
        )

    def test_no_package_persists_sanitized_failed_attempt(self):
        member = self.env["res.partner"].create(
            {
                "name": "Kiosk No Package Member",
                "membership": "KBB-NO-PACKAGE",
                "branch_code": self.branch.company_registry,
                "home_branch_code": self.branch.company_registry,
                "customer_rank": 1,
            }
        )

        result, checkin = self._submit_direct(member=member)

        self.assertEqual(
            result,
            {
                "checkin_id": checkin.checkin_uuid,
                "status": "failed",
                "message": "Check-in is not allowed.",
            },
        )
        self.assertEqual(checkin.state, "failed")
        self.assertEqual(checkin.checkin_type, "gym")
        self.assertEqual(checkin.result_code, "CHECKIN_NOT_ALLOWED")
        self.assertTrue(checkin.completed_at)

    def test_legacy_wrapper_preserves_exact_no_package_error_payload(self):
        member = self.env["res.partner"].create(
            {
                "name": "Kiosk Legacy No Package Member",
                "membership": "KBB-LEGACY-NO-PACKAGE",
                "branch_code": self.branch.company_registry,
                "home_branch_code": self.branch.company_registry,
                "customer_rank": 1,
            }
        )

        result = self.kiosk_model.action_check_in(
            member.membership,
            latitude=1.3521,
            longitude=103.8198,
        )

        self.assertEqual(
            result,
            {
                "success": False,
                "error": "No valid gym package available",
                "result": None,
            },
        )

    def test_class_without_package_stays_unattended_and_persists_failure(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "am_fitness.max_active_bookings", "10"
        )
        fitness_class = self.env["fitness.class"].create(
            {
                "name": "Kiosk No Package Class",
                "code": "KBB-NO-PACKAGE-CLASS",
                "company_id": self.branch.id,
            }
        )
        studio = self.env["branch.studio"].create(
            {
                "name": "Kiosk No Package Studio",
                "company_id": self.branch.id,
                "spot_max": 4,
            }
        )
        start = fields.Datetime.now() + timedelta(minutes=30)
        schedule = self.env["class.schedule"].create(
            {
                "class_id": fitness_class.id,
                "studio_id": studio.id,
                "company_id": self.branch.id,
                "start_datetime": start,
                "end_datetime": start + timedelta(hours=1),
                "state": "completed",
                "class_period_type": "normal",
            }
        )
        booking = self.env["class.booking"].create(
            {
                "partner_id": self.member.id,
                "class_schedule_id": schedule.id,
                "company_id": self.branch.id,
                "state": "booked",
            }
        )
        self.gym_package.state = "expired"

        result, checkin = self._submit_direct()

        self.assertEqual(result["status"], "failed")
        self.assertEqual(checkin.result_code, "CHECKIN_NOT_ALLOWED")
        self.assertEqual(booking.state, "booked")
        self.assertFalse(booking.package_usage_id)

    def test_expected_domain_errors_rollback_partial_effects_and_persist_failure(self):
        usage_count = self.env["gym.usage"].search_count(
            [("partner_id", "=", self.member.id)]
        )
        log_count = self.env["gym.entry.log"].search_count(
            [("partner_id", "=", self.member.id)]
        )
        package_qty = self.gym_package.qty

        def partial_effect(checkin, package):
            self.env["gym.usage"].create(
                {
                    "partner_id": self.member.id,
                    "service_package_id": package.id,
                    "state": "used",
                    "company_id": self.branch.id,
                }
            )
            self.env["gym.entry.log"].create(
                {
                    "partner_id": self.member.id,
                    "branch_id": self.branch.id,
                    "service_package_id": package.id,
                    "entry_time": checkin.checkin_time,
                }
            )
            raise ValidationError("sensitive domain detail")

        with patch.object(
            type(self.env["member.checkin"]),
            "_perform_gym_effect",
            autospec=True,
            side_effect=partial_effect,
        ):
            result, checkin = self._submit_direct()

        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["message"], "Check-in is not allowed.")
        self.assertEqual(checkin.state, "failed")
        self.assertEqual(checkin.result_code, "CHECKIN_NOT_ALLOWED")
        self.assertNotIn("sensitive", checkin.remarks or "")
        self.assertEqual(
            self.env["gym.usage"].search_count(
                [("partner_id", "=", self.member.id)]
            ),
            usage_count,
        )
        self.assertEqual(
            self.env["gym.entry.log"].search_count(
                [("partner_id", "=", self.member.id)]
            ),
            log_count,
        )
        self.assertEqual(self.gym_package.qty, package_qty)

    def test_user_error_is_sanitized_and_unexpected_error_escapes(self):
        checkin_count = self.env["member.checkin"].search_count(
            [("partner_id", "=", self.member.id)]
        )
        checkin_type = type(self.env["member.checkin"])

        with patch.object(
            checkin_type,
            "_perform_gym_effect",
            autospec=True,
            side_effect=UserError("private business detail"),
        ):
            result, checkin = self._submit_direct()
        self.assertEqual(result["status"], "failed")
        self.assertEqual(checkin.result_code, "CHECKIN_NOT_ALLOWED")
        self.assertNotIn("private", result["message"])

        with self.assertRaisesRegex(RuntimeError, "infrastructure"):
            with self.cr.savepoint():
                with patch.object(
                    checkin_type,
                    "_perform_gym_effect",
                    autospec=True,
                    side_effect=RuntimeError("infrastructure"),
                ):
                    self._submit_direct()
        self.assertEqual(
            self.env["member.checkin"].search_count(
                [("partner_id", "=", self.member.id)]
            ),
            checkin_count + 1,
        )
