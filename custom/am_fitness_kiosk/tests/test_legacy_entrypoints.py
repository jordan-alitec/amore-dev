from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests.common import tagged

from .test_checkin_baseline import TestCheckinBaseline


@tagged("post_install", "-at_install")
class TestLegacyEntrypoints(TestCheckinBaseline):
    def _latest_checkin(self):
        return self.env["member.checkin"].search(
            [("partner_id", "=", self.member.id)], order="id desc", limit=1
        )

    def test_manual_terminal_service_transitions_once_after_effect(self):
        bus_model = type(self.env["bus.bus"])

        def effect(checkin, scan_at):
            entry = self.env["gym.entry.log"].create(
                {
                    "partner_id": self.member.id,
                    "branch_id": self.branch.id,
                    "entry_time": scan_at,
                }
            )
            return {"gym_entry_log_id": entry.id}

        with patch.object(bus_model, "_sendone", autospec=True) as sendone:
            checkin = self.env["member.checkin"]._record_manual_terminal(
                self.member,
                self.branch,
                "gym",
                effect,
                scan_at=fields.Datetime.now(),
            )

        self.assertEqual(checkin.state, "success")
        self.assertEqual(checkin.result_code, "GYM_CHECKIN_SUCCESS")
        self.assertTrue(checkin.completed_at)
        self.assertTrue(checkin.business_date)
        self.assertTrue(checkin.gym_entry_log_id)
        self.assertEqual(checkin.version, 2)
        sendone.assert_called_once()

    def test_manual_terminal_rolls_back_partial_expected_failure(self):
        def effect(_checkin, scan_at):
            self.env["gym.entry.log"].create(
                {
                    "partner_id": self.member.id,
                    "branch_id": self.branch.id,
                    "entry_time": scan_at,
                }
            )
            raise ValidationError("package unavailable")

        before = self.env["gym.entry.log"].search_count(
            [("partner_id", "=", self.member.id)]
        )
        checkin = self.env["member.checkin"]._record_manual_terminal(
            self.member, self.branch, "gym", effect
        )

        self.assertEqual(checkin.state, "failed")
        self.assertEqual(checkin.result_code, "DOMAIN_ERROR")
        self.assertTrue(checkin.completed_at)
        self.assertEqual(
            self.env["gym.entry.log"].search_count(
                [("partner_id", "=", self.member.id)]
            ),
            before,
        )

    def test_wizard_checkin_finishes_a_canonical_attempt(self):
        wizard = self.env["wiz.member.checkin"].with_company(self.branch).create(
            {
                "partner_id": self.member.id,
                "checkin_time": fields.Datetime.now(),
                "latitude": 1.3521,
                "longitude": 103.8198,
            }
        )

        action = wizard.action_checkin()
        checkin = self._latest_checkin()

        self.assertEqual(action["tag"], "display_notification")
        self.assertIn(checkin.state, {"success", "failed", "blocked"})
        self.assertNotEqual(checkin.state, "pending")
        self.assertTrue(checkin.business_date)

    def test_legacy_kiosk_entrypoint_uses_canonical_terminal_attempt(self):
        kiosk = self.env["class.booking"].with_company(self.branch)
        model_type = type(kiosk)
        with patch.object(
            model_type,
            "_check_location_distance",
            autospec=True,
            return_value={"is_valid": True, "distance": 0.0},
        ):
            result = kiosk.auto_checkin_all_member_activities(
                self.member.membership, 1.3521, 103.8198
            )
        checkin = self._latest_checkin()

        self.assertTrue(result["success"], result)
        self.assertNotEqual(checkin.state, "pending")
        self.assertTrue(checkin.result_code)
        self.assertTrue(checkin.business_date)

    def test_pt_backdoor_never_leaves_effect_bearing_pending_rows(self):
        pt_product = self.env["product.product"].create(
            {
                "name": "Legacy Entrypoint PT Package",
                "detailed_type": "service",
                "am_type": "service",
                "division": "pt",
                "package_qty": 3,
                "qty_unit": "entry",
                "required_fitness_package": False,
            }
        )
        today = fields.Date.today()
        package = self.env["service.package"].create(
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
                "name": "Legacy Entrypoint Trainer",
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

        self.assertTrue(booking.action_employee_backdoor_checkin())
        first_usage_count = self.env["package.usage"].search_count(
            [("pt_booking_id", "=", booking.id)]
        )
        first_qty = package.qty
        self.assertFalse(booking.action_employee_backdoor_checkin())

        checkins = self.env["member.checkin"].search(
            [("partner_id", "=", self.member.id)]
        )
        self.assertFalse(checkins.filtered(lambda record: record.state == "pending"))
        self.assertEqual(
            self.env["package.usage"].search_count(
                [("pt_booking_id", "=", booking.id)]
            ),
            first_usage_count,
        )
        self.assertEqual(package.qty, first_qty)
