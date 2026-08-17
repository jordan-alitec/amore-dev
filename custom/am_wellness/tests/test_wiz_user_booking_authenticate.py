# -*- coding: utf-8 -*-

from unittest.mock import patch

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install", "am_wellness")
class TestWizUserBookingAuthenticate(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_b = cls.env["res.company"].create({"name": "Wellness Test Company B"})

        cls.user = cls.env["res.users"].create(
            {
                "name": "Wellness Staff User",
                "login": "wellness_staff_user@example.com",
                "email": "wellness_staff_user@example.com",
                "company_id": cls.env.company.id,
                "company_ids": [(6, 0, [cls.env.company.id, cls.company_b.id])],
                "groups_id": [(4, cls.env.ref("base.group_user").id)],
            }
        )
        cls.employee = cls.env["hr.employee"].create(
            {
                "name": "Wellness Staff",
                "company_id": cls.env.company.id,
                "user_id": cls.user.id,
                "barcode": "WELLNESS-001",
            }
        )
        cls.therapist = cls.env["hr.employee"].create(
            {
                "name": "Therapist B",
                "company_id": cls.company_b.id,
                "barcode": "THERAPIST-002",
            }
        )

    def _patch_credentials(self, user):
        return patch.object(type(user), "_check_credentials", return_value=True)

    def test_action_authenticate_allows_user_company_access_even_if_employee_company_differs(self):
        from odoo.addons.am_wellness.wizards import wiz_user_booking_authenticate as module

        wizard = self.env["wiz.user.booking.authenticate"].create(
            {
                "badge": self.employee.barcode,
                "pwd": "secret",
                "therapist_id": self.therapist.id,
            }
        )

        with self._patch_credentials(self.user), patch.object(
            module.WizUserBookingAuthenticate,
            "_search_employee_by_badge",
            return_value=self.employee,
        ), patch.object(
            module.WizUserBookingAuthenticate,
            "_call_edit_wizard",
            return_value={"type": "ir.actions.act_window_close"},
        ):
            action = wizard.action_authenticate()

        self.assertEqual(action["type"], "ir.actions.act_window_close")

    def test_action_authenticate_rejects_therapist_company_not_allowed_for_user(self):
        from odoo.addons.am_wellness.wizards import wiz_user_booking_authenticate as module

        limited_user = self.env["res.users"].create(
            {
                "name": "Limited Wellness Staff",
                "login": "limited_wellness_staff@example.com",
                "email": "limited_wellness_staff@example.com",
                "company_id": self.env.company.id,
                "company_ids": [(6, 0, [self.env.company.id])],
                "groups_id": [(4, self.env.ref("base.group_user").id)],
            }
        )
        limited_employee = self.env["hr.employee"].create(
            {
                "name": "Limited Wellness Staff",
                "company_id": self.env.company.id,
                "user_id": limited_user.id,
                "barcode": "WELLNESS-003",
            }
        )

        wizard = self.env["wiz.user.booking.authenticate"].create(
            {
                "badge": limited_employee.barcode,
                "pwd": "secret",
                "therapist_id": self.therapist.id,
            }
        )

        with self._patch_credentials(limited_user), patch.object(
            module.WizUserBookingAuthenticate,
            "_search_employee_by_badge",
            return_value=limited_employee,
        ):
            with self.assertRaises(AccessError):
                wizard.action_authenticate()
