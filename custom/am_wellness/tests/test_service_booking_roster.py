# -*- coding: utf-8 -*-

from datetime import datetime, timedelta
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install", "am_wellness")
class TestServiceBookingRoster(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({
            "name": "Roster Test Member",
            "customer_rank": 1,
        })
        cls.therapist = cls.env["hr.employee"].create({
            "name": "Roster Test Therapist",
            "company_id": cls.env.company.id,
        })
        cls.staff_user = cls.env["res.users"].create({
            "name": "Roster Test Staff User",
            "login": "roster_test_staff_user@example.com",
            "email": "roster_test_staff_user@example.com",
            "groups_id": [(4, cls.env.ref("base.group_user").id)],
        })
        cls.staff_employee = cls.env["hr.employee"].create({
            "name": "Roster Test Staff",
            "company_id": cls.env.company.id,
            "user_id": cls.staff_user.id,
        })
        cls.category = cls.env["product.activity.type"].create({
            "name": "Roster Test Service",
            "duration": 1,
        })
        today = datetime.now()
        month = today.month + 1
        year = today.year
        if month > 12:
            month = 1
            year += 1
        cls.start_dt = today.replace(year=year, month=month, day=15, hour=10, minute=0, second=0, microsecond=0)
        cls.end_dt = cls.start_dt + timedelta(hours=1)

    def _booking_vals(self, mobile_app_booking=False):
        return {
            "partner_id": self.partner.id,
            "therapist_id": self.therapist.id,
            "datetime_start": self.start_dt,
            "datetime_end": self.end_dt,
            "booking_date": self.start_dt.date(),
            "category_id": self.category.id,
            "mobile_app_booking": mobile_app_booking,
        }

    def test_backend_booking_allows_therapist_outside_roster(self):
        booking = self.env["service.booking"].create(self._booking_vals())

        self.assertTrue(booking.exists())
        self.assertFalse(booking.mobile_app_booking)

    def test_mobile_booking_requires_therapist_roster_slot(self):
        service_booking_model = type(self.env["service.booking"])

        with patch.object(service_booking_model, "_validate_member_booking_rules", return_value=None):
            with self.assertRaisesRegex(UserError, "Therapist is not available"):
                self.env["service.booking"].create(self._booking_vals(mobile_app_booking=True))

    def _create_mobile_booking(self, day_offset=0, state="pending"):
        service_booking_model = type(self.env["service.booking"])
        partner_model = type(self.env["res.partner"])
        start_dt = self.start_dt + timedelta(days=day_offset)
        vals = self._booking_vals(mobile_app_booking=True)
        vals.update({
            "datetime_start": start_dt,
            "datetime_end": start_dt + timedelta(hours=1),
            "booking_date": start_dt.date(),
            "state": state,
        })
        with patch.object(service_booking_model, "_check_therapist_calendar_availability", return_value=None):
            with patch.object(partner_model, "has_allowed_service_type", return_value=True):
                return self.env["service.booking"].create(vals)

    def test_mobile_monthly_overflow_waiting_list_is_allowed_once(self):
        self._create_mobile_booking(day_offset=0)
        self._create_mobile_booking(day_offset=1)

        waitlist_booking = self._create_mobile_booking(day_offset=2, state="waiting_list")

        self.assertEqual(waitlist_booking.state, "waiting_list")

    def test_mobile_monthly_second_waiting_list_overflow_is_blocked(self):
        self._create_mobile_booking(day_offset=0)
        self._create_mobile_booking(day_offset=1)
        self._create_mobile_booking(day_offset=2, state="waiting_list")

        with self.assertRaisesRegex(UserError, "already has a waiting list booking"):
            self._create_mobile_booking(day_offset=3, state="waiting_list")

    def test_backend_booking_not_limited_by_mobile_monthly_rule(self):
        self._create_mobile_booking(day_offset=0)
        self._create_mobile_booking(day_offset=1)
        self._create_mobile_booking(day_offset=2, state="waiting_list")

        start_dt = self.start_dt + timedelta(days=4)
        vals = self._booking_vals(mobile_app_booking=False)
        vals.update({
            "datetime_start": start_dt,
            "datetime_end": start_dt + timedelta(hours=1),
            "booking_date": start_dt.date(),
        })
        backend_booking = self.env["service.booking"].create(
            vals
        )

        self.assertTrue(backend_booking.exists())

    def test_mobile_wizard_routes_monthly_overflow_to_waiting_list(self):
        self._create_mobile_booking(day_offset=0)
        self._create_mobile_booking(day_offset=1)
        service_booking_model = type(self.env["service.booking"])
        partner_model = type(self.env["res.partner"])
        start_dt = self.start_dt + timedelta(days=2)
        wizard = self.env["wiz.edit.booking"].create({
            "partner_id": self.partner.id,
            "therapist_id": self.therapist.id,
            "employee_id": self.staff_employee.id,
            "datetime_start": start_dt,
            "datetime_end": start_dt + timedelta(hours=1),
            "booking_date": start_dt.date(),
            "category_id": self.category.id,
            "mobile_app_booking": True,
        })

        with patch.object(service_booking_model, "_check_therapist_calendar_availability", return_value=None):
            with patch.object(partner_model, "has_allowed_service_type", return_value=True):
                wizard.create_booking()

        booking = self.env["service.booking"].search([
            ("partner_id", "=", self.partner.id),
            ("datetime_start", "=", start_dt),
            ("datetime_end", "=", start_dt + timedelta(hours=1)),
        ], limit=1)
        self.assertEqual(booking.state, "waiting_list")
