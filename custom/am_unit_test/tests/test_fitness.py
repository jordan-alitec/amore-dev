# -*- coding: utf-8 -*-

from datetime import datetime, timedelta
import xml.etree.ElementTree as ET

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import tagged

from .common import AmUnitTestCase


@tagged("post_install", "-at_install", "am_unit_test")
class TestFitnessHelpers(AmUnitTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.studio = cls.env["branch.studio"].create(
            {"name": "Unit Test Studio", "company_id": cls.env.company.id, "spot_max": 4}
        )
        cls.fitness_class = cls.env["fitness.class"].create(
            {"name": "Unit Test Class", "code": "UTC-1", "company_id": cls.env.company.id}
        )

    def test_schedule_name_and_time_helpers(self):
        schedule = self.env["class.schedule"].create(
            {
                "class_id": self.fitness_class.id,
                "studio_id": self.studio.id,
                "company_id": self.env.company.id,
                "start_datetime": datetime(2026, 5, 1, 2, 0, 0),
                "end_datetime": datetime(2026, 5, 1, 3, 0, 0),
            }
        )
        schedule.invalidate_recordset(["name", "class_limit", "booking_limit"])
        self.assertIn("Unit Test Class", schedule.name)
        self.assertIn("01 May 2026", schedule.name)
        self.assertEqual(schedule.class_limit, 4)
        self.assertEqual(schedule.booking_limit, 0)

    def test_onchange_hour_fields_and_booking_wizard(self):
        schedule = self.env["class.schedule"].new({"start_hour": "10", "start_minute": "15"})
        schedule._onchange_start_hour()
        schedule._onchange_start_minute()
        self.assertEqual(schedule.end_hour, "11")
        self.assertEqual(schedule.end_minute, "15")

        selection = self.env["wiz.select.spot"].with_context(
            default_available_spot="2, 4, bad, 6"
        )._get_available_spot_selection()
        self.assertEqual([x[0] for x in selection], ["2", "4", "6"])

    def test_button_book_class_opens_wizard(self):
        schedule = self.env["class.schedule"].create(
            {
                "class_id": self.fitness_class.id,
                "studio_id": self.studio.id,
                "company_id": self.env.company.id,
                "start_datetime": datetime(2026, 5, 1, 2, 0, 0),
                "end_datetime": datetime(2026, 5, 1, 3, 0, 0),
            }
        )
        action = schedule.button_book_class()
        self.assertEqual(action["res_model"], "wiz.book.class")
        self.assertEqual(action["target"], "new")

    def test_suspension_block_message_uses_suspension_period(self):
        partner = self.env["res.partner"].create({"name": "Suspended Fitness Member"})
        self.env["partner.suspension.history"].create(
            {
                "partner_id": partner.id,
                "from_date": fields.Date.to_date("2026-07-01"),
                "to_date": fields.Date.to_date("2026-07-31"),
                "state": "done",
            }
        )

        message = partner._get_fitness_suspension_booking_block_message(
            fields.Date.to_date("2026-07-15")
        )

        self.assertEqual(
            message,
            "There is a suspension request from 2026-07-01 to 2026-07-31",
        )

    def test_class_booking_create_raises_suspension_period_message(self):
        self.env["ir.config_parameter"].sudo().set_param("am_fitness.max_active_bookings", "10")
        partner = self.env["res.partner"].create({"name": "Suspended Class Booking Member"})
        self.env["partner.suspension.history"].create(
            {
                "partner_id": partner.id,
                "from_date": fields.Date.to_date("2026-07-01"),
                "to_date": fields.Date.to_date("2026-07-31"),
                "state": "done",
            }
        )
        schedule = self.env["class.schedule"].create(
            {
                "class_id": self.fitness_class.id,
                "studio_id": self.studio.id,
                "company_id": self.env.company.id,
                "start_datetime": datetime(2026, 7, 15, 2, 0, 0),
                "end_datetime": datetime(2026, 7, 15, 3, 0, 0),
                "state": "registration",
            }
        )

        with self.assertRaisesRegex(
            UserError,
            "There is a suspension request from 2026-07-01 to 2026-07-31",
        ):
            self.env["class.booking"].create(
                {
                    "partner_id": partner.id,
                    "class_schedule_id": schedule.id,
                    "company_id": self.env.company.id,
                }
            )

    def test_class_booking_blocks_new_package_when_active_fitness_package_exists(self):
        self.env["ir.config_parameter"].sudo().set_param("am_fitness.max_active_bookings", "10")
        other_company = self.env["res.company"].create(
            {
                "name": "Unit Test Other Fitness Branch",
                "currency_id": self.env.company.currency_id.id,
            }
        )
        partner = self.env["res.partner"].create({"name": "Second Fitness Package Member"})
        product_template = self.env["product.template"].create(
            {
                "name": "Second Package Blocking Fitness Product",
                "detailed_type": "service",
                "am_type": "service",
                "division": "fitness",
                "class_period_type": "normal",
            }
        )
        package_values = {
            "partner_id": partner.id,
            "product_id": product_template.product_variant_id.id,
            "purchased_qty": 3,
            "qty": 3,
            "class_period_type": "normal",
        }
        self.env["service.package"].create(
            {
                **package_values,
                "state": "valid",
                "start_date": fields.Date.to_date("2026-01-01"),
                "expiry_date": fields.Date.to_date("2026-12-31"),
                "usage_branch_ids": [(6, 0, [other_company.id])],
            }
        )
        self.env["service.package"].create(
            {
                **package_values,
                "state": "new",
            }
        )
        schedule = self.env["class.schedule"].create(
            {
                "class_id": self.fitness_class.id,
                "studio_id": self.studio.id,
                "company_id": self.env.company.id,
                "start_datetime": datetime(2026, 7, 15, 2, 0, 0),
                "end_datetime": datetime(2026, 7, 15, 3, 0, 0),
                "state": "registration",
            }
        )

        with self.assertRaisesRegex(UserError, "No valid package found for this member."):
            self.env["class.booking"].create(
                {
                    "partner_id": partner.id,
                    "class_schedule_id": schedule.id,
                    "company_id": self.env.company.id,
                }
            )

    def test_completed_schedule_exposes_branch_manager_booking_button(self):
        view = self.env.ref("am_fitness.class_schedule_view_form")
        root = ET.fromstring(view.arch_db)

        buttons = [
            button
            for button in root.findall(".//button")
            if button.attrib.get("name") == "button_book_class"
        ]

        self.assertTrue(
            any(
                button.attrib.get("states") == "completed"
                and button.attrib.get("groups") == "am_master.group_branch_manager"
                for button in buttons
            )
        )

    def test_completed_schedule_show_up_marks_attended_and_uses_package(self):
        self.env["ir.config_parameter"].sudo().set_param("am_fitness.max_active_bookings", "10")
        partner = self.env["res.partner"].create(
            {"name": "Completed Class Member", "customer_rank": 1}
        )
        product_template = self.env["product.template"].create(
            {
                "name": "Completed Class Fitness Package",
                "detailed_type": "service",
                "am_type": "service",
                "division": "fitness",
                "class_period_type": "normal",
            }
        )
        service_package = self.env["service.package"].create(
            {
                "partner_id": partner.id,
                "product_id": product_template.product_variant_id.id,
                "state": "valid",
                "purchased_qty": 3,
                "qty": 3,
                "start_date": fields.Date.to_date("2026-01-01"),
                "expiry_date": fields.Date.to_date("2026-12-31"),
                "class_period_type": "normal",
            }
        )
        schedule = self.env["class.schedule"].create(
            {
                "class_id": self.fitness_class.id,
                "studio_id": self.studio.id,
                "company_id": self.env.company.id,
                "start_datetime": datetime(2026, 6, 1, 2, 0, 0),
                "end_datetime": datetime(2026, 6, 1, 3, 0, 0),
                "state": "completed",
            }
        )
        booking = self.env["class.booking"].create(
            {
                "partner_id": partner.id,
                "class_schedule_id": schedule.id,
                "service_package_id": service_package.id,
                "company_id": self.env.company.id,
            }
        )

        result = booking.sudo().with_context(
            fitness_kiosk_member_checkin=True,
            fitness_kiosk_check_in_by="Member Kiosk",
        ).button_set_show_up()

        self.assertTrue(result)
        self.assertEqual(booking.state, "attended")
        self.assertTrue(booking.package_usage_id)
        self.assertEqual(booking.package_usage_id.state, "used")
        self.assertEqual(service_package.qty, 2)

    def test_package_usage_source_marks_class_and_gym_links(self):
        partner = self.env["res.partner"].create({"name": "Unit Test Fitness Source"})
        usage = self.env["package.usage"].create(
            {
                "partner_id": partner.id,
                "start_datetime": fields.Datetime.now(),
                "package_type": "service",
            }
        )

        self.assertEqual(usage.fitness_usage_source, "Manual / Other")

        self.env["class.booking"].create(
            {
                "partner_id": partner.id,
                "package_usage_id": usage.id,
            }
        )
        usage.invalidate_recordset(["fitness_usage_source"])
        self.assertEqual(usage.fitness_usage_source, "Fitness Class")

        self.env.cr.execute(
            """
            INSERT INTO gym_usage
                (partner_id, package_usage_id, state, company_id, create_uid, create_date, write_uid, write_date)
            VALUES
                (%s, %s, 'used', %s, %s, NOW(), %s, NOW())
            """,
            (partner.id, usage.id, self.env.company.id, self.env.uid, self.env.uid),
        )
        self.env["gym.usage"].invalidate_model()
        usage.invalidate_recordset(["fitness_usage_source"])
        self.assertEqual(usage.fitness_usage_source, "Fitness Class, Gym Check-In")
