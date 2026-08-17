# -*- coding: utf-8 -*-

from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from odoo import fields
from odoo.tests.common import tagged

from .common import AmUnitTestCase


@tagged("post_install", "-at_install", "am_unit_test")
class TestPersonalTrainerFlows(AmUnitTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = cls.create_test_user("am_unit_test_pt")
        cls.employee = cls.env["hr.employee"].create(
            {
                "name": "PT Staff",
                "company_id": cls.env.company.id,
                "user_id": cls.user.id,
                "barcode": "PT-001",
                "trainer_booking": True,
            }
        )
        cls.partner = cls.env["res.partner"].create({"name": "PT Member"})

    def _patch_credentials(self):
        return patch.object(type(self.user), "_check_credentials", return_value=True)

    def test_booking_authentication_opens_create_wizard_with_defaults(self):
        from odoo.addons.am_personal_trainer.wizards import wiz_booking_authentication as module

        with self._patch_credentials(), patch.object(module.WizBookingAuthentication, "_search_employee_by_badge", return_value=self.employee):
            wizard = self.env["wiz.booking.authentication"].create(
                {
                    "badge": self.employee.barcode,
                    "password": "secret",
                    "datetime_start": fields.Datetime.now(),
                    "datetime_end": fields.Datetime.now() + timedelta(hours=1),
                    "trainer_id": self.employee.id,
                    "partner_id": self.partner.id,
                }
            )
            action = wizard.action_authenticate_and_create()

        self.assertEqual(action["res_model"], "trainer.booking")
        self.assertEqual(action["target"], "new")
        self.assertEqual(action["context"]["default_created_by_employee_id"], self.employee.id)
        self.assertEqual(action["context"]["default_partner_id"], self.partner.id)

    def test_edit_authentication_opens_existing_booking(self):
        from odoo.addons.am_personal_trainer.models import res_partner as partner_module
        from odoo.addons.am_personal_trainer.models import trainer_booking as booking_module
        from odoo.addons.am_personal_trainer.wizards import wiz_edit_authentication as edit_module

        fake_package = SimpleNamespace(
            product_id=SimpleNamespace(product_tmpl_id=SimpleNamespace(required_fitness_package=False))
        )

        start_dt = fields.Datetime.now() + timedelta(days=1)
        end_dt = start_dt + timedelta(hours=1)
        with patch.object(booking_module.TrainerBooking, "_validate_pt_booking_date_window", return_value=None), patch.object(
            booking_module.TrainerBooking, "_has_trainer_conflict", return_value=False
        ), patch.object(
            partner_module.ResPartner, "get_single_pt_package", return_value=fake_package
        ), patch.object(
            partner_module.ResPartner, "has_valid_pt_package", return_value=True
        ), patch.object(
            partner_module.ResPartner, "check_member_availability", return_value=True
        ):
            booking = self.env["trainer.booking"].create(
                {
                    "partner_id": self.partner.id,
                    "trainer_id": self.employee.id,
                    "datetime_start": start_dt,
                    "datetime_end": end_dt,
                    "company_id": self.env.company.id,
                }
            )

        with self._patch_credentials(), patch.object(edit_module.WizEditAuthentication, "_search_employee_by_badge", return_value=self.employee):
            wizard = self.env["wiz.edit.authentication"].create(
                {
                    "booking_id": booking.id,
                    "badge": self.employee.barcode,
                    "password": "secret",
                }
            )
            action = wizard.action_authenticate_and_edit()

        self.assertEqual(action["res_model"], "trainer.booking")
        self.assertEqual(action["res_id"], booking.id)
        self.assertEqual(action["target"], "current")

    def test_booking_respects_record_company_for_member_availability(self):
        from odoo.addons.am_personal_trainer.models import res_partner as partner_module
        from odoo.addons.am_personal_trainer.models import trainer_booking as booking_module

        company_b = self.env["res.company"].create({"name": "PT Company B"})
        employee_b = self.env["hr.employee"].create(
            {
                "name": "PT Staff B",
                "company_id": company_b.id,
                "barcode": "PT-002",
                "trainer_booking": True,
            }
        )
        fake_package = SimpleNamespace(
            product_id=SimpleNamespace(product_tmpl_id=SimpleNamespace(required_fitness_package=False))
        )
        start_dt = fields.Datetime.now() + timedelta(days=2)
        end_dt = start_dt + timedelta(hours=1)

        with patch.object(booking_module.TrainerBooking, "_validate_pt_booking_date_window", return_value=None), patch.object(
            booking_module.TrainerBooking, "_has_trainer_conflict", return_value=False
        ), patch.object(
            partner_module.ResPartner, "get_single_pt_package", return_value=fake_package
        ), patch.object(
            partner_module.ResPartner, "has_valid_pt_package", return_value=True
        ):
            self.env["trainer.booking"].create(
                {
                    "partner_id": self.partner.id,
                    "trainer_id": self.employee.id,
                    "datetime_start": start_dt,
                    "datetime_end": end_dt,
                    "company_id": self.env.company.id,
                }
            )

        with patch.object(booking_module.TrainerBooking, "_validate_pt_booking_date_window", return_value=None), patch.object(
            booking_module.TrainerBooking, "_has_trainer_conflict", return_value=False
        ), patch.object(
            partner_module.ResPartner, "get_single_pt_package", return_value=fake_package
        ), patch.object(
            partner_module.ResPartner, "has_valid_pt_package", return_value=True
        ):
            booking = self.env["trainer.booking"].create(
                {
                    "partner_id": self.partner.id,
                    "trainer_id": employee_b.id,
                    "datetime_start": start_dt,
                    "datetime_end": end_dt,
                    "company_id": company_b.id,
                }
            )

        self.assertEqual(booking.company_id, company_b)
