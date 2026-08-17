from datetime import datetime, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCheckinBaseline(TransactionCase):
    """Characterize the side effects of the current kiosk check-in flow."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.branch = cls.env["res.company"].create(
            {
                "name": "Kiosk Baseline Branch",
                "company_registry": "KBB",
            }
        )
        cls.member = cls.env["res.partner"].create(
            {
                "name": "Kiosk Baseline Member",
                "membership": "KBB-BASELINE",
                "branch_code": cls.branch.company_registry,
                "home_branch_code": cls.branch.company_registry,
                "customer_rank": 1,
                "tz": "UTC",
            }
        )
        cls.fitness_product = cls.env["product.product"].create(
            {
                "name": "Kiosk Baseline Fitness Package",
                "detailed_type": "service",
                "am_type": "service",
                "division": "fitness",
                "class_period_type": "normal",
                "package_qty": 3,
                "qty_unit": "entry",
            }
        )
        today = fields.Date.today()
        cls.gym_package = cls.env["service.package"].create(
            {
                "partner_id": cls.member.id,
                "product_id": cls.fitness_product.id,
                "state": "valid",
                "purchased_qty": 3,
                "qty": 3,
                "start_date": today - timedelta(days=1),
                "expiry_date": today + timedelta(days=30),
                "class_period_type": "normal",
                "usage_branch_ids": [(6, 0, cls.branch.ids)],
            }
        )
        cls.kiosk_model = cls.env["res.partner"].with_context(
            am_fitness_kiosk_company_id=cls.branch.id,
            am_fitness_kiosk_company_registry=cls.branch.company_registry,
        )

    def _check_in(self):
        result = self.kiosk_model.action_check_in(
            self.member.membership,
            latitude=1.3521,
            longitude=103.8198,
        )
        self.assertTrue(result["success"], result.get("error"))
        return self.env["member.checkin"].search(
            [("partner_id", "=", self.member.id)],
            order="id desc",
            limit=1,
        )

    def test_class_checkin_captures_canonical_attendance_and_package_effects(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "am_fitness.max_active_bookings", "10"
        )
        fitness_class = self.env["fitness.class"].create(
            {
                "name": "Kiosk Baseline Class",
                "code": "KBB-BASELINE",
                "company_id": self.branch.id,
            }
        )
        studio = self.env["branch.studio"].create(
            {
                "name": "Kiosk Baseline Studio",
                "company_id": self.branch.id,
                "spot_max": 4,
            }
        )
        now = fields.Datetime.now()
        schedule = self.env["class.schedule"].create(
            {
                "class_id": fitness_class.id,
                "studio_id": studio.id,
                "company_id": self.branch.id,
                "start_datetime": now + timedelta(minutes=30),
                "end_datetime": now + timedelta(minutes=90),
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

        member_checkin = self._check_in()

        self.assertEqual(booking.state, "attended")
        self.assertTrue(booking.member_check_in_time)
        self.assertEqual(booking.check_in_by, "Kiosk")
        self.assertEqual(booking.service_package_id, self.gym_package)
        self.assertTrue(booking.package_usage_id)
        self.assertEqual(booking.package_usage_id.state, "used")
        self.assertEqual(booking.package_usage_id.service_package_id, self.gym_package)
        self.assertEqual(booking.package_usage_id.qty, 1)
        self.assertEqual(self.gym_package.qty, 2)
        self.assertEqual(member_checkin.class_booking_ids, booking)
        self.assertFalse(member_checkin.package_usage_ids)
        self.assertFalse(member_checkin.gym_entry_log_id)

    def test_gym_checkin_captures_usage_entry_log_and_package_effects(self):
        member_checkin = self._check_in()

        gym_usages = self.env["gym.usage"].search(
            [("partner_id", "=", self.member.id)]
        )
        gym_entry_logs = self.env["gym.entry.log"].search(
            [("partner_id", "=", self.member.id)]
        )

        self.assertEqual(len(gym_usages), 1)
        self.assertEqual(len(gym_entry_logs), 1)
        gym_usage = gym_usages.ensure_one()
        gym_entry_log = gym_entry_logs.ensure_one()
        self.assertEqual(gym_usage.state, "used")
        self.assertEqual(gym_usage.company_id, self.branch)
        self.assertEqual(gym_usage.service_package_id, self.gym_package)
        self.assertTrue(gym_usage.package_usage_id)
        self.assertEqual(gym_usage.package_usage_id.state, "used")
        self.assertEqual(gym_usage.package_usage_id.service_package_id, self.gym_package)
        self.assertEqual(gym_usage.package_usage_id.qty, 1)
        self.assertEqual(self.gym_package.qty, 2)
        self.assertTrue(gym_entry_log)
        self.assertEqual(gym_entry_log.branch_id, self.branch)
        self.assertEqual(gym_entry_log.service_package_id, self.gym_package)
        self.assertEqual(member_checkin.gym_entry_log_id, gym_entry_log)
        self.assertFalse(member_checkin.class_booking_ids)
        self.assertFalse(member_checkin.package_usage_ids)

    def test_one_scan_processes_all_eligible_class_bookings(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "am_fitness.max_active_bookings", "10"
        )
        fitness_class = self.env["fitness.class"].create(
            {
                "name": "Kiosk Multiple Booking Class",
                "code": "KBB-MULTIPLE",
                "company_id": self.branch.id,
            }
        )
        studios = self.env["branch.studio"].create(
            [
                {
                    "name": "Kiosk Multiple Booking Studio %s" % sequence,
                    "company_id": self.branch.id,
                    "spot_max": 4,
                }
                for sequence in (1, 2)
            ]
        )
        # Pin the scan at Singapore noon so the inherited regression remains
        # deterministic around the real local midnight and never creates a
        # deliberately late R1 booking merely to stay on one usage day.
        test_now = datetime.combine(fields.Date.today(), datetime.min.time()) + timedelta(
            hours=4
        )
        bookings = self.env["class.booking"]
        with patch.object(fields.Datetime, "now", return_value=test_now):
            for studio, (start_minutes, end_minutes) in zip(
                studios, ((1, 6), (6, 11))
            ):
                schedule = self.env["class.schedule"].create(
                    {
                        "class_id": fitness_class.id,
                        "studio_id": studio.id,
                        "company_id": self.branch.id,
                        "start_datetime": test_now + timedelta(minutes=start_minutes),
                        "end_datetime": test_now + timedelta(minutes=end_minutes),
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

            member_checkin = self._check_in()

        self.assertEqual(len(bookings), 2)
        self.assertEqual(set(bookings.mapped("state")), {"attended"})
        package_usage = bookings[0].package_usage_id
        self.assertTrue(package_usage)
        for booking in bookings:
            self.assertEqual(booking.service_package_id, self.gym_package)
            self.assertEqual(booking.package_usage_id, package_usage)
        self.assertEqual(package_usage.state, "used")
        self.assertEqual(self.gym_package.qty, 2)
        self.assertEqual(
            set(member_checkin.class_booking_ids.ids),
            set(bookings.ids),
        )
