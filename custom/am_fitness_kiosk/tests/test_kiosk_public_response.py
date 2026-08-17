import json
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests.common import HttpCase, tagged

from odoo.addons.am_fitness_kiosk.controllers.main import FitnessKioskController
from odoo.addons.am_fitness_kiosk.models.res_partner import ResPartner

from .test_checkin_baseline import TestCheckinBaseline


FORBIDDEN_PUBLIC_KEYS = {
    "member_name",
    "membership_id",
    "partner_id",
    "request_id",
    "result_code",
    "origin_block_code",
    "alerts",
    "class_title",
    "minutes_late",
    "staff_name",
    "allow_gym_state",
    "allow_gym_expires_at",
    "invoice_ids",
    "birthday",
    "package_balance",
    "locker_id",
    "referral_id",
}


def _assert_safe_projection(testcase, response, expected_status, expected_message):
    testcase.assertEqual(set(response), {"checkin_id", "status", "message"})
    testcase.assertEqual(response["status"], expected_status)
    testcase.assertEqual(response["message"], expected_message)
    serialized = json.dumps(response).lower()
    for key in FORBIDDEN_PUBLIC_KEYS:
        testcase.assertNotIn(key, response)
        testcase.assertNotIn(key, serialized)


@tagged("post_install", "-at_install")
class TestKioskPublicResponse(TestCheckinBaseline):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.branch.write({"latitude": 1.3521, "longitude": 103.8198})

    def _token_payload(self, member=None, branch=None, **overrides):
        member = member or self.member
        branch = branch or self.branch
        payload = {
            "m": member.membership,
            "la": 1.3521,
            "lo": 103.8198,
            "bc": branch.company_registry,
            "exp": int((fields.Datetime.now() + timedelta(minutes=2)).timestamp()),
        }
        payload.update(overrides)
        return payload

    def _public_dispatch(self, request_id, member=None, payload=None, args=None):
        args = args or [
            "kq.public-response-token",
            1.3521,
            103.8198,
            request_id,
        ]
        with patch.object(
            ResPartner,
            "_get_kiosk_qr_token_payload",
            return_value=(True, payload or self._token_payload(member), None),
        ):
            return FitnessKioskController()._dispatch_public_partner_method(
                self.kiosk_model,
                "action_check_in",
                args,
                {},
                environ={},
            )

    def _create_late_booking(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "am_fitness.max_active_bookings", "10"
        )
        start_at = fields.Datetime.now() - timedelta(minutes=20)
        fitness_class = self.env["fitness.class"].create(
            {
                "name": "Public Response R1 Class",
                "code": "PUBLIC-R1-%s" % self.id(),
                "company_id": self.branch.id,
            }
        )
        studio = self.env["branch.studio"].create(
            {
                "name": "Public Response R1 Studio",
                "company_id": self.branch.id,
                "spot_max": 4,
            }
        )
        schedule = self.env["class.schedule"].create(
            {
                "class_id": fitness_class.id,
                "studio_id": studio.id,
                "company_id": self.branch.id,
                "start_datetime": start_at,
                "end_datetime": start_at + timedelta(hours=1),
                "state": "completed",
                "class_period_type": "normal",
            }
        )
        return self.env["class.booking"].create(
            {
                "partner_id": self.member.id,
                "class_schedule_id": schedule.id,
                "company_id": self.branch.id,
                "state": "booked",
            }
        )

    def test_public_r1_response_is_exact_and_private(self):
        self._create_late_booking()

        response = self._public_dispatch(
            "58a93d19-451a-4a68-8a8f-77244c176f53"
        )

        _assert_safe_projection(
            self,
            response,
            "blocked",
            "Please contact the front desk for assistance.",
        )
        self.assertTrue(response["checkin_id"])
        self.assertIsInstance(response["checkin_id"], str)
        self.assertEqual(len(response["checkin_id"]), 36)

    def test_public_success_and_failure_use_only_safe_projection(self):
        success = self._public_dispatch(
            "403dd568-0009-4ff1-b6a8-554c50e16644"
        )
        _assert_safe_projection(self, success, "success", "Check-in successful.")

        missing = self.env["res.partner"].create(
            {
                "name": "Public Missing Package Member",
                "membership": "PUBLIC-NO-PACKAGE",
                "branch_code": self.branch.company_registry,
                "home_branch_code": self.branch.company_registry,
                "customer_rank": 1,
            }
        )
        failed = self._public_dispatch(
            "d3199e14-f04f-4b98-8990-a56305a7121b", member=missing
        )
        _assert_safe_projection(
            self,
            failed,
            "failed",
            "Check-in is not allowed.",
        )

    def test_direct_partner_caller_retains_legacy_shape(self):
        response = self.kiosk_model.action_check_in(
            self.member.membership,
            1.3521,
            103.8198,
            request_id="2a84bb88-75c7-4455-bdee-019fc9cff52d",
        )

        self.assertEqual(set(response), {"success", "result"})
        self.assertEqual(response["result"]["member_name"], self.member.name)

    def test_generic_portal_rpc_cannot_forge_plain_membership_scan(self):
        portal_user = self.env["res.users"].create(
            {
                "name": "Kiosk Forged Portal Caller",
                "login": "kiosk-forged-portal-caller",
                "groups_id": [(6, 0, self.env.ref("base.group_portal").ids)],
            }
        )
        before = self.env["member.checkin"].search_count([])

        response = self.kiosk_model.with_user(portal_user).action_check_in(
            self.member.membership,
            1.3521,
            103.8198,
            request_id="9ad27a93-e8c5-480f-8ca3-ce4e649e717a",
        )

        self.assertFalse(response["success"])
        self.assertEqual(response["error"], "Invalid kiosk session")
        self.assertEqual(self.env["member.checkin"].search_count([]), before)

    def test_internal_rpc_cannot_forge_a_noncurrent_branch_context(self):
        other_branch = self.env["res.company"].create(
            {
                "name": "Forged Kiosk Branch",
                "company_registry": "FORGED-KIOSK-BRANCH",
            }
        )
        internal_user = self.env["res.users"].create(
            {
                "name": "Branch A Kiosk Caller",
                "login": "branch-a-kiosk-caller",
                "company_id": self.branch.id,
                "company_ids": [(6, 0, self.branch.ids)],
                "groups_id": [(6, 0, self.env.ref("base.group_user").ids)],
            }
        )
        model = self.env["res.partner"].with_user(internal_user).with_context(
            am_fitness_kiosk_company_id=other_branch.id,
            am_fitness_kiosk_company_registry=other_branch.company_registry,
        )

        response = model.action_check_in(
            self.member.membership,
            1.3521,
            103.8198,
            request_id="11ea8d24-3a0d-4ad6-a73d-363d7883cd9b",
        )

        self.assertFalse(response["success"])
        self.assertEqual(response["error"], "Invalid kiosk session")

    def test_public_dispatch_rejects_plain_membership_without_lookup_or_effect(self):
        before = self.env["member.checkin"].search_count([])

        response = self._public_dispatch(
            "56137a53-d0ec-4ae0-bdd4-628fb500dbcf",
            args=[
                self.member.membership,
                1.3521,
                103.8198,
                "56137a53-d0ec-4ae0-bdd4-628fb500dbcf",
            ],
        )

        self.assertEqual(response["status"], "failed")
        self.assertFalse(response["checkin_id"])
        self.assertEqual(self.env["member.checkin"].search_count([]), before)

    def test_public_dispatch_requires_canonical_bounded_uuid(self):
        before = self.env["member.checkin"].search_count([])
        invalid_args = (
            ["kq.token", 1.3521, 103.8198],
            ["kq.token", 1.3521, 103.8198, "not-a-uuid"],
            ["kq.token", 1.3521, 103.8198, "A" * 129],
            [
                " kq.token",
                1.3521,
                103.8198,
                "56137a53-d0ec-4ae0-bdd4-628fb500dbcf",
            ],
            [
                "kq.token",
                1.3521,
                103.8198,
                "56137A53-D0EC-4AE0-BDD4-628FB500DBCF",
            ],
        )

        for args in invalid_args:
            with self.subTest(args=args):
                response = self._public_dispatch(None, args=args)
                self.assertEqual(response["status"], "failed")
                self.assertFalse(response["checkin_id"])
        self.assertEqual(self.env["member.checkin"].search_count([]), before)

    def test_public_dispatch_revalidates_branch_expiry_and_location(self):
        request_ids = iter(
            (
                "06709a37-b082-4f69-935d-c1f74056cc4e",
                "1e5f8cae-94ce-413a-beb4-aa98d2db55f8",
                "044d9458-91d2-4894-b8e3-54343ac2facd",
                "040d13f1-d544-4734-9a28-795f8176fe66",
            )
        )
        invalid_payloads_and_args = (
            (self._token_payload(bc="OTHER"), None),
            (self._token_payload(exp=1), None),
            (self._token_payload(la=0.0, lo=0.0), None),
            (self._token_payload(), ["kq.token", 0.0, 0.0]),
        )
        before = self.env["member.checkin"].search_count([])

        for payload, args_prefix in invalid_payloads_and_args:
            request_id = next(request_ids)
            args = (args_prefix or ["kq.token", 1.3521, 103.8198]) + [request_id]
            with self.subTest(payload=payload, args=args):
                response = self._public_dispatch(
                    request_id,
                    payload=payload,
                    args=args,
                )
                self.assertEqual(response["status"], "failed")
                self.assertFalse(response["checkin_id"])
        self.assertEqual(self.env["member.checkin"].search_count([]), before)


@tagged("post_install", "-at_install")
class TestKioskPublicResponseHttp(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.branch = cls.env["res.company"].create(
            {
                "name": "Public HTTP Kiosk Branch",
                "company_registry": "PUBLIC-HTTP",
                "latitude": 1.3521,
                "longitude": 103.8198,
            }
        )
        cls.member = cls.env["res.partner"].create(
            {
                "name": "Public HTTP Private Member",
                "membership": "PUBLIC-HTTP-MEMBER",
                "branch_code": cls.branch.company_registry,
                "home_branch_code": cls.branch.company_registry,
                "customer_rank": 1,
                "tz": "UTC",
            }
        )
        product = cls.env["product.product"].create(
            {
                "name": "Public HTTP Fitness Package",
                "detailed_type": "service",
                "am_type": "service",
                "division": "fitness",
                "class_period_type": "normal",
                "package_qty": 3,
                "qty_unit": "entry",
            }
        )
        today = fields.Date.today()
        cls.env["service.package"].create(
            {
                "partner_id": cls.member.id,
                "product_id": product.id,
                "state": "valid",
                "purchased_qty": 3,
                "qty": 3,
                "start_date": today - timedelta(days=1),
                "expiry_date": today + timedelta(days=30),
                "class_period_type": "normal",
                "usage_branch_ids": [(6, 0, cls.branch.ids)],
            }
        )
        cls.env["ir.config_parameter"].sudo().set_param(
            "am_fitness.max_active_bookings", "10"
        )
        start_at = fields.Datetime.now() - timedelta(minutes=20)
        fitness_class = cls.env["fitness.class"].create(
            {
                "name": "Public HTTP R1 Class",
                "code": "PUBLIC-HTTP-R1",
                "company_id": cls.branch.id,
            }
        )
        studio = cls.env["branch.studio"].create(
            {
                "name": "Public HTTP R1 Studio",
                "company_id": cls.branch.id,
                "spot_max": 4,
            }
        )
        schedule = cls.env["class.schedule"].create(
            {
                "class_id": fitness_class.id,
                "studio_id": studio.id,
                "company_id": cls.branch.id,
                "start_datetime": start_at,
                "end_datetime": start_at + timedelta(hours=1),
                "state": "completed",
                "class_period_type": "normal",
            }
        )
        cls.env["class.booking"].create(
            {
                "partner_id": cls.member.id,
                "class_schedule_id": schedule.id,
                "company_id": cls.branch.id,
                "state": "booked",
            }
        )

    def _json_rpc(self, registry, method, args):
        return self.url_open(
            "/amore/kiosk/%s/rpc" % registry,
            data=json.dumps(
                {
                    "jsonrpc": "2.0",
                    "method": "call",
                    "params": {
                        "model": "res.partner",
                        "method": method,
                        "args": args,
                        "kwargs": {},
                    },
                    "id": 1,
                }
            ),
            headers={"Content-Type": "application/json"},
        ).json()["result"]

    def test_valid_anonymous_qr_route_returns_exact_private_r1_and_replays(self):
        self.url_open("/amore/kiosk/%s" % self.branch.company_registry)
        token_payload = {
            "m": self.member.membership,
            "la": self.branch.latitude,
            "lo": self.branch.longitude,
            "bc": self.branch.company_registry,
            "exp": int((fields.Datetime.now() + timedelta(minutes=2)).timestamp()),
        }

        request_id = "a750d1d5-1ba1-435d-9593-7fb35be93af4"
        action_args = [
            "kq.public-http-token",
            self.branch.latitude,
            self.branch.longitude,
            request_id,
        ]
        with patch.object(
            ResPartner,
            "_get_kiosk_qr_token_payload",
            return_value=(True, token_payload, None),
        ):
            first = self._json_rpc(
                self.branch.company_registry, "action_check_in", action_args
            )
            replay = self._json_rpc(
                self.branch.company_registry, "action_check_in", action_args
            )

        _assert_safe_projection(
            self,
            first,
            "blocked",
            "Please contact the front desk for assistance.",
        )
        self.assertEqual(replay, first)
        checkin = self.env["member.checkin"].search(
            [("request_id", "=", request_id)]
        ).ensure_one()
        self.assertEqual(first["checkin_id"], checkin.checkin_uuid)
        self.assertEqual(checkin.request_id, request_id)
        self.assertEqual(checkin.company_id, self.branch)
        self.assertEqual(checkin.partner_id, self.member)

    def test_public_rpc_rejects_unbound_session_without_pii(self):
        response = self._json_rpc(
            "UNKNOWN", "action_check_in", ["MEMBER", 1.0, 2.0, "uuid"]
        )

        self.assertEqual(
            response,
            {
                "checkin_id": False,
                "status": "failed",
                "message": "Unable to process kiosk request.",
            },
        )
        self.assertNotIn("member", json.dumps(response).lower())

    def test_anonymous_member_enumeration_method_is_not_allowed(self):
        self.url_open("/amore/kiosk/%s" % self.branch.company_registry)

        response = self._json_rpc(
            self.branch.company_registry,
            "kiosk_find_similar_members",
            [self.member.membership[:4]],
        )

        self.assertIsInstance(response, dict)
        self.assertEqual(response.get("success"), False)
        serialized = json.dumps(response).lower()
        self.assertNotIn(self.member.name.lower(), serialized)
        self.assertNotIn(self.member.membership.lower(), serialized)
        self.assertNotIn(str(self.member.id), serialized)

    def test_anonymous_token_preview_exposes_coordinates_but_no_member_identity(self):
        self.url_open("/amore/kiosk/%s" % self.branch.company_registry)
        token_payload = {
            "m": self.member.membership,
            "la": self.branch.latitude,
            "lo": self.branch.longitude,
            "bc": self.branch.company_registry,
            "exp": int((fields.Datetime.now() + timedelta(minutes=2)).timestamp()),
        }

        with patch.object(
            ResPartner,
            "_get_kiosk_qr_token_payload",
            return_value=(True, token_payload, None),
        ):
            response = self._json_rpc(
                self.branch.company_registry,
                "kiosk_decrypt_qr_payload",
                ["kq.public-preview-token"],
            )

        self.assertEqual(
            response,
            {
                "success": True,
                "decrypted_data": {
                    "latitude": self.branch.latitude,
                    "longitude": self.branch.longitude,
                },
                "error": False,
            },
        )
        serialized = json.dumps(response).lower()
        self.assertNotIn(self.member.membership.lower(), serialized)
        self.assertNotIn(self.member.name.lower(), serialized)
