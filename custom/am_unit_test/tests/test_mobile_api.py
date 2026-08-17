# -*- coding: utf-8 -*-

import json
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests.common import tagged

from .common import AmUnitTestCase


@tagged("post_install", "-at_install", "am_unit_test")
class TestMobileApiHelpers(AmUnitTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "Mobile API Member"})
        cls.partner.membership = "MOBILE-001"
        cls.controller = cls.env["ir.http"]

    def _make_request(self, data=None, params=None, path="/amore/api/test", method="POST"):
        return SimpleNamespace(
            jsonrequest=data if isinstance(data, dict) else {},
            httprequest=SimpleNamespace(
                data=b"" if data is None else (data if isinstance(data, bytes) else json.dumps(data).encode("utf-8")),
                headers={},
                path=path,
                method=method,
                remote_addr="127.0.0.1",
            ),
            params=params or {},
            env=self.env,
        )

    def test_extract_member_identifier_from_json_and_params(self):
        from odoo.addons.am_mobile_api.controllers import general as module

        controller = module.AmoreApiController()
        fake_request = self._make_request(data={"member_id": "12345"})
        with patch.object(module, "request", fake_request):
            self.assertEqual(controller._extract_member_identifier_for_rate_limit(), "12345")

        fake_request = self._make_request(params={"membership_id": "ABCDE"})
        with patch.object(module, "request", fake_request):
            self.assertEqual(controller._extract_member_identifier_for_rate_limit(), "ABCDE")

    def test_rate_limit_helper_returns_none_when_disabled_or_missing_client(self):
        from odoo.addons.am_mobile_api.controllers import general as module

        controller = module.AmoreApiController()
        fake_request = self._make_request(data={"member_id": "12345"})
        icp = self.env["ir.config_parameter"].sudo()
        icp.set_param("am_mobile_api.member_rate_limit_enabled", "False")
        with patch.object(module, "request", fake_request):
            self.assertIsNone(controller._enforce_member_rate_limit())

    def test_partner_lookup_by_membership_raises_for_unknown_member(self):
        from odoo.addons.am_mobile_api.controllers import fitness as fitness_module

        controller = fitness_module.AmoreFitnessApiController()
        fake_request = self._make_request()
        with patch.object(fitness_module, "request", fake_request):
            self.assertEqual(controller._get_partner_by_membership("MOBILE-001"), self.partner)
            with self.assertRaises(ValidationError):
                controller._get_partner_by_membership("DOES-NOT-EXIST")

    def test_format_helpers_build_expected_payloads(self):
        from odoo.addons.am_mobile_api.controllers import fitness as fitness_module

        controller = fitness_module.AmoreFitnessApiController()
        fake_schedule = SimpleNamespace(
            id=10,
            class_id=SimpleNamespace(name="Yoga"),
            instructor_name="Jane",
            replacement_instructor_id=False,
            instructor_id=SimpleNamespace(short_code="J1"),
            studio_id=SimpleNamespace(name="Studio A", id=20, spot_max=12),
            company_id=SimpleNamespace(id=30, name="Branch A"),
            start_datetime=SimpleNamespace(strftime=lambda fmt: "2026-05-01T10:00:00"),
            end_datetime=SimpleNamespace(strftime=lambda fmt: "2026-05-01T11:00:00"),
            class_limit=12,
            booking_limit=8,
            booking_ids_active_no_cancel=self.env["class.booking"].browse(),
            available=4,
            state="registration",
            create_date=None,
            write_date=None,
        )
        payload = controller._format_fitness_class(fake_schedule)
        self.assertEqual(payload["class_name"], "Yoga")
        self.assertEqual(payload["studio_name"], "Studio A")
        self.assertEqual(payload["branch_name"], "Branch A")
        self.assertEqual(payload["api_booking_limit"], 8)

    def test_fitness_class_booking_returns_suspension_period_message(self):
        from odoo.addons.am_mobile_api.controllers import fitness as fitness_module

        partner = self.env["res.partner"].create({
            "name": "Mobile Suspended Fitness Member",
            "membership": "MOBILE-SUSPENDED-001",
        })
        self.env["partner.suspension.history"].create(
            {
                "partner_id": partner.id,
                "from_date": fields.Date.to_date("2026-07-01"),
                "to_date": fields.Date.to_date("2026-07-31"),
                "state": "done",
            }
        )
        studio = self.env["branch.studio"].create(
            {"name": "Mobile Unit Studio", "company_id": self.env.company.id, "spot_max": 4}
        )
        fitness_class = self.env["fitness.class"].create(
            {"name": "Mobile Unit Class", "code": "MOBILE-UTC", "company_id": self.env.company.id}
        )
        schedule = self.env["class.schedule"].create(
            {
                "class_id": fitness_class.id,
                "studio_id": studio.id,
                "company_id": self.env.company.id,
                "start_datetime": datetime(2026, 7, 15, 2, 0, 0),
                "end_datetime": datetime(2026, 7, 15, 3, 0, 0),
                "state": "registration",
            }
        )

        controller = fitness_module.AmoreFitnessApiController()
        fake_request = self._make_request(
            data={
                "class_id": schedule.id,
                "membership_id": "MOBILE-SUSPENDED-001",
            },
            path="/amore/api/fitness-classes/book",
        )
        with patch.object(fitness_module, "request", fake_request):
            response = controller.book_fitness_class()

        self.assertFalse(response["success"])
        self.assertEqual(response["code"], 400)
        self.assertEqual(
            response["error"],
            "There is a suspension request from 2026-07-01 to 2026-07-31",
        )

    def test_partner_profile_write_posts_external_update_payload(self):
        from odoo.addons.am_mobile_api.models import res_partner as partner_module

        partner = self.env["res.partner"].create({
            "name": "Jane Tan",
            "membership": "M0001234",
            "email": "old@example.com",
            "mobile": "6588717098",
            "birthdate": "1990-06-15",
            "branch_code": "PS",
            "gender": "f",
            "emergency_contact": "John Tan",
            "emergency_contact_no": "6598765432",
        })
        icp = self.env["ir.config_parameter"].sudo()
        icp.set_param(
            "am_mobile_api.profile_update_url",
            "https://mapi.aims.amorefitness.com/api/odoo/profile-update",
        )
        icp.set_param("am_mobile_api.profile_update_auth", "Basic 123456")
        calls = []

        def fake_post(url, json=None, headers=None, timeout=None):
            calls.append({
                "url": url,
                "json": json,
                "headers": headers,
                "timeout": timeout,
            })
            return SimpleNamespace(ok=True, status_code=200, text="OK")

        with patch.object(partner_module, "requests", SimpleNamespace(post=fake_post), create=True):
            partner.write({"email": "jane@example.com"})

        self.assertEqual(len(calls), 1)
        self.assertEqual(
            calls[0]["url"],
            "https://mapi.aims.amorefitness.com/api/odoo/profile-update",
        )
        self.assertEqual(calls[0]["headers"]["Authorization"], "Basic 123456")
        self.assertEqual(calls[0]["json"], {
            "membership_id": "M0001234",
            "name": "Jane Tan",
            "email": "jane@example.com",
            "mobile": "6588717098",
            "birthdate": "1990-06-15",
            "branch_code": "PS",
            "gender": "f",
            "emergency_contact": "John Tan",
            "emergency_contact_no": "6598765432",
        })
