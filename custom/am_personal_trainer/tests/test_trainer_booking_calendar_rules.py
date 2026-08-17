# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install", "am_personal_trainer")
class TestTrainerBookingCalendarRules(TransactionCase):

    def _create_booking(self, state):
        start = fields.Datetime.now()
        end = start + timedelta(hours=1)
        return self.env["trainer.booking"].create({
            "datetime_start": start,
            "datetime_end": end,
            "state": state,
        })

    def test_action_view_booking_opens_readonly_popup(self):
        booking = self._create_booking("book")

        action = booking.action_view_booking()

        self.assertEqual(action["type"], "ir.actions.act_window")
        self.assertEqual(action["res_model"], "trainer.booking")
        self.assertEqual(action["target"], "new")
        self.assertEqual(action["res_id"], booking.id)
        self.assertIn("view_id", action)
        self.assertEqual(action["views"][0][0], action["view_id"])

    def test_complete_booking_cannot_change_schedule(self):
        booking = self._create_booking("complete")

        with self.assertRaises(ValidationError):
            booking.write({
                "datetime_start": booking.datetime_start + timedelta(hours=1),
                "datetime_end": booking.datetime_end + timedelta(hours=1),
            })

    def test_cancelled_booking_cannot_change_schedule(self):
        booking = self._create_booking("cancelled")

        with self.assertRaises(ValidationError):
            booking.write({
                "datetime_start": booking.datetime_start + timedelta(hours=1),
                "datetime_end": booking.datetime_end + timedelta(hours=1),
            })

    def test_booked_booking_can_change_schedule(self):
        booking = self._create_booking("book")
        new_start = booking.datetime_start + timedelta(hours=1)
        new_end = booking.datetime_end + timedelta(hours=1)

        booking.write({
            "datetime_start": new_start,
            "datetime_end": new_end,
        })

        self.assertEqual(booking.datetime_start, new_start)
        self.assertEqual(booking.datetime_end, new_end)
