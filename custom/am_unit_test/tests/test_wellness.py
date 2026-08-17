# -*- coding: utf-8 -*-

from datetime import datetime, timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import tagged

from .common import AmUnitTestCase


@tagged("post_install", "-at_install", "am_unit_test")
class TestWellnessBookingWizards(AmUnitTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "Am Unit Test Wellness"})
        cls.user = cls.create_test_user("am_unit_test_wellness")
        cls.employee = cls.env["hr.employee"].create(
            {
                "name": "Wellness Staff",
                "company_id": cls.env.company.id,
                "user_id": cls.user.id,
                "service_booking": True,
            }
        )

    def _make_wizard(self, **extra):
        vals = {
            "employee_id": self.employee.id,
            "partner_id": self.partner.id,
            "datetime_start": fields.Datetime.to_string(fields.Datetime.now() + timedelta(hours=2)),
            "datetime_end": fields.Datetime.to_string(fields.Datetime.now() + timedelta(hours=3)),
        }
        vals.update(extra)
        return self.env["wiz.edit.booking"].create(vals)

    def test_get_datetime_uses_user_timezone(self):
        self.env.user.write({"tz": "Asia/Kuala_Lumpur"})
        wizard = self.env["wiz.edit.booking"].new({})
        result = wizard.get_datetime("2026-05-01", "10", "30")
        self.assertEqual(fields.Datetime.to_string(result), "2026-05-01 02:30:00")

    def test_verify_mandatory_fields_requires_partner_and_employee(self):
        wizard = self.env["wiz.edit.booking"].create({"employee_id": self.employee.id})
        with self.assertRaises(UserError):
            wizard.verify_mandatory_fields()

    def test_create_and_modify_booking(self):
        wizard = self._make_wizard()
        action = wizard.create_booking()
        self.assertEqual(action["type"], "ir.actions.act_window_close")

        booking = self.env["service.booking"].search(
            [("partner_id", "=", self.partner.id), ("employee_id", "=", self.employee.id)],
            limit=1,
            order="id desc",
        )
        self.assertTrue(booking)
        self.assertEqual(booking.state, "waiting_list")

        modify = self._make_wizard(
            booking_id=booking.id,
            remark="Updated wellness note",
        )
        modify.confirm_modify()
        booking.invalidate_recordset(["remark"])
        self.assertEqual(booking.remark, "Updated wellness note")
