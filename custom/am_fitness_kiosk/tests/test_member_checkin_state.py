from uuid import UUID, uuid4

from psycopg2 import IntegrityError

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestMemberCheckinState(TransactionCase):
    """Define the durable kiosk attempt and branch-setting contracts."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.branch = cls.env["res.company"].create({"name": "State Test Branch"})
        cls.member = cls.env["res.partner"].create(
            {
                "name": "State Test Member",
                "membership": "STATE-TEST",
                "customer_rank": 1,
            }
        )
        cls.lifecycle_admin = cls.env["res.users"].create(
            {
                "name": "Lifecycle Admin",
                "login": "lifecycle-admin",
                "company_id": cls.branch.id,
                "company_ids": [(6, 0, cls.branch.ids)],
                "groups_id": [
                    (6, 0, cls.env.ref("am_master.group_admin").ids)
                ],
            }
        )

    def _create_checkin(self, **values):
        return self.env["member.checkin"].create(
            {
                "partner_id": self.member.id,
                "company_id": self.branch.id,
                **values,
            }
        )

    def test_new_checkin_has_durable_defaults(self):
        checkin = self._create_checkin()

        self.assertEqual(checkin.state, "pending")
        self.assertEqual(checkin.version, 1)
        self.assertEqual(checkin.allow_gym_state, "none")
        self.assertFalse(checkin.allow_gym_granted_at)
        self.assertFalse(checkin.allow_gym_consumed_at)
        self.assertFalse(checkin.allow_gym_cancelled_at)
        self.assertEqual(str(UUID(checkin.checkin_uuid)), checkin.checkin_uuid)

    def test_checkin_type_uses_explicit_contract_values(self):
        selection = self.env["member.checkin"]._fields["checkin_type"].selection

        self.assertEqual(
            selection,
            [
                ("class", "Class"),
                ("gym", "Gym"),
                ("pt", "Personal Training"),
                ("wellness", "Wellness"),
            ],
        )

    def test_state_selections_use_exact_contract_values(self):
        model = self.env["member.checkin"]

        self.assertEqual(
            model._fields["state"].selection,
            [
                ("legacy", "Legacy"),
                ("pending", "Pending"),
                ("blocked", "Blocked"),
                ("waiting_rescan", "Waiting for Rescan"),
                ("success", "Successful"),
                ("failed", "Failed"),
                ("cancelled", "Cancelled"),
            ],
        )
        self.assertEqual(
            model._fields["allow_gym_state"].selection,
            [
                ("none", "Not Granted"),
                ("granted", "Granted"),
                ("consumed", "Consumed"),
                ("expired", "Expired"),
                ("cancelled", "Cancelled"),
            ],
        )

    def test_result_code_constants_are_stable(self):
        model = type(self.env["member.checkin"])

        self.assertEqual(
            {
                "RESULT_CLASS_SUCCESS": model.RESULT_CLASS_SUCCESS,
                "RESULT_GYM_SUCCESS": model.RESULT_GYM_SUCCESS,
                "RESULT_PT_SUCCESS": model.RESULT_PT_SUCCESS,
                "RESULT_R1_CLASS_LATE": model.RESULT_R1_CLASS_LATE,
                "RESULT_PACKAGE_NOT_ELIGIBLE_FOR_BRANCH": (
                    model.RESULT_PACKAGE_NOT_ELIGIBLE_FOR_BRANCH
                ),
                "RESULT_BOOKING_CANCELLED": model.RESULT_BOOKING_CANCELLED,
                "RESULT_CLASS_INACTIVE": model.RESULT_CLASS_INACTIVE,
                "RESULT_MEMBER_SUSPENDED": model.RESULT_MEMBER_SUSPENDED,
                "RESULT_CHECKIN_NOT_ALLOWED": model.RESULT_CHECKIN_NOT_ALLOWED,
                "RESULT_DOMAIN_ERROR": model.RESULT_DOMAIN_ERROR,
                "RESULT_LEGACY_SUCCESS": model.RESULT_LEGACY_SUCCESS,
                "RESULT_LEGACY_UNKNOWN": model.RESULT_LEGACY_UNKNOWN,
            },
            {
                "RESULT_CLASS_SUCCESS": "CLASS_CHECKIN_SUCCESS",
                "RESULT_GYM_SUCCESS": "GYM_CHECKIN_SUCCESS",
                "RESULT_PT_SUCCESS": "PT_CHECKIN_SUCCESS",
                "RESULT_R1_CLASS_LATE": "R1_CLASS_LATE",
                "RESULT_PACKAGE_NOT_ELIGIBLE_FOR_BRANCH": (
                    "PACKAGE_NOT_ELIGIBLE_FOR_BRANCH"
                ),
                "RESULT_BOOKING_CANCELLED": "BOOKING_CANCELLED",
                "RESULT_CLASS_INACTIVE": "CLASS_INACTIVE",
                "RESULT_MEMBER_SUSPENDED": "MEMBER_SUSPENDED",
                "RESULT_CHECKIN_NOT_ALLOWED": "CHECKIN_NOT_ALLOWED",
                "RESULT_DOMAIN_ERROR": "DOMAIN_ERROR",
                "RESULT_LEGACY_SUCCESS": "LEGACY_SUCCESS",
                "RESULT_LEGACY_UNKNOWN": "LEGACY_UNKNOWN",
            },
        )

    def test_consumed_allow_gym_requires_consumed_timestamp(self):
        with self.assertRaisesRegex(ValidationError, "consumption timestamp"):
            self._create_checkin(
                state="success",
                checkin_type="gym",
                result_code="GYM_CHECKIN_SUCCESS",
                origin_block_code="R1_CLASS_LATE",
                allow_gym_state="consumed",
            )

    def test_consumed_allow_gym_requires_successful_r1_gym_combination(self):
        with self.assertRaisesRegex(ValidationError, "successful R1 gym rescan"):
            self._create_checkin(
                state="blocked",
                checkin_type="class",
                result_code="R1_CLASS_LATE",
                origin_block_code="R1_CLASS_LATE",
                allow_gym_state="consumed",
                allow_gym_consumed_at=fields.Datetime.now(),
            )

    def test_consumed_timestamp_requires_exact_consumed_result_combination(self):
        with self.assertRaisesRegex(ValidationError, "consumed Allow Gym state"):
            self._create_checkin(
                state="success",
                checkin_type="gym",
                result_code="GYM_CHECKIN_SUCCESS",
                origin_block_code="R1_CLASS_LATE",
                allow_gym_state="none",
                allow_gym_consumed_at=fields.Datetime.now(),
            )

    def test_waiting_rescan_requires_r1_state_combination(self):
        with self.assertRaisesRegex(ValidationError, "R1 late-class block"):
            self._create_checkin(
                state="waiting_rescan",
                checkin_type="gym",
                result_code="R1_CLASS_LATE",
                allow_gym_state="granted",
            )

    def test_granted_allow_gym_requires_waiting_rescan(self):
        with self.assertRaisesRegex(ValidationError, "granted Allow Gym"):
            self._create_checkin(
                state="blocked",
                checkin_type="class",
                result_code="R1_CLASS_LATE",
                origin_block_code="R1_CLASS_LATE",
                allow_gym_state="granted",
            )

    def test_blocked_state_requires_exact_r1_combination(self):
        with self.assertRaisesRegex(ValidationError, "exact R1"):
            self._create_checkin(
                state="blocked",
                checkin_type="gym",
                result_code="CHECKIN_NOT_ALLOWED",
            )

    def test_modern_success_result_requires_matching_type(self):
        with self.assertRaisesRegex(ValidationError, "result does not match"):
            self._create_checkin(
                state="success",
                checkin_type="class",
                result_code="GYM_CHECKIN_SUCCESS",
            )

    def test_pending_state_cannot_carry_a_terminal_result(self):
        with self.assertRaisesRegex(ValidationError, "pending check-in"):
            self._create_checkin(
                state="pending",
                checkin_type="gym",
                result_code="CHECKIN_NOT_ALLOWED",
            )

    def test_direct_lifecycle_write_requires_private_transition_service(self):
        checkin = self._create_checkin()

        with self.assertRaisesRegex(AccessError, "lifecycle service"):
            checkin.write(
                {
                    "state": "failed",
                    "result_code": "CHECKIN_NOT_ALLOWED",
                }
            )

    def test_forged_lifecycle_context_cannot_bypass_transition_service(self):
        checkin = self._create_checkin()

        with self.assertRaisesRegex(AccessError, "lifecycle service"):
            checkin.with_context(
                _am_fitness_kiosk_lifecycle_write=True
            ).write(
                {
                    "state": "failed",
                    "result_code": "CHECKIN_NOT_ALLOWED",
                }
            )

    def test_privileged_direct_terminal_create_requires_lifecycle_service(self):
        model = self.env["member.checkin"].with_user(
            self.lifecycle_admin
        ).with_company(self.branch)

        with self.assertRaisesRegex(AccessError, "lifecycle service"):
            model.create(
                {
                    "partner_id": self.member.id,
                    "company_id": self.branch.id,
                    "state": "failed",
                    "result_code": "CHECKIN_NOT_ALLOWED",
                }
            )

    def test_checkin_uuid_is_immutable_outside_lifecycle_service(self):
        checkin = self._create_checkin()

        with self.assertRaisesRegex(AccessError, "lifecycle service"):
            checkin.with_user(self.lifecycle_admin).with_company(
                self.branch
            ).write({"checkin_uuid": str(uuid4())})

    def test_company_kiosk_settings_have_contract_defaults(self):
        company = self.env["res.company"].new({})

        self.assertEqual(company.kiosk_late_class_grace_minutes, 10)
        self.assertEqual(company.kiosk_allow_gym_lifetime_minutes, 10)
        self.assertEqual(company.kiosk_package_warning_percent, 75)
        self.assertEqual(company.kiosk_locker_warning_percent, 10)

    def test_company_warning_percentages_accept_only_zero_through_one_hundred(self):
        for field_name in (
            "kiosk_package_warning_percent",
            "kiosk_locker_warning_percent",
        ):
            company = self.env["res.company"].create(
                {"name": "Kiosk Threshold %s" % field_name}
            )
            company[field_name] = 0
            company[field_name] = 100
            with self.assertRaises(ValidationError):
                company[field_name] = -1
            with self.assertRaises(ValidationError):
                company[field_name] = 101

    def test_company_timing_settings_reject_unsafe_values(self):
        company = self.env["res.company"].create({"name": "Kiosk Timing"})
        company.kiosk_late_class_grace_minutes = 0
        company.kiosk_allow_gym_lifetime_minutes = 1

        with self.assertRaises(ValidationError):
            company.kiosk_late_class_grace_minutes = -1
        with self.assertRaises(ValidationError):
            company.kiosk_allow_gym_lifetime_minutes = 0

    def _assert_unique_field(self, field_name):
        value = "duplicate-value"
        self._create_checkin(**{field_name: value})

        with self.assertRaises(IntegrityError), mute_logger("odoo.sql_db"):
            with self.cr.savepoint():
                self._create_checkin(**{field_name: value})

    def test_checkin_uuid_is_unique(self):
        self._assert_unique_field("checkin_uuid")

    def test_request_id_is_unique(self):
        self._assert_unique_field("request_id")

    def test_rescan_request_id_is_unique(self):
        self._assert_unique_field("rescan_request_id")

    def test_member_checkin_views_use_explicit_type_values(self):
        search_arch = self.env.ref(
            "am_fitness_kiosk.view_member_checkin_search"
        ).arch_db
        kanban_arch = self.env.ref(
            "am_fitness_kiosk.view_member_checkin_kanban"
        ).arch_db

        self.assertIn("'gym'", search_arch)
        self.assertIn("'wellness'", search_arch)
        self.assertIn(
            "record.checkin_type.raw_value == 'wellness' || "
            "record.checkin_type.raw_value == 'service'",
            kanban_arch,
        )
        self.assertIn(
            "record.checkin_type.raw_value == 'gym' || "
            "record.checkin_type.raw_value == 'general'",
            kanban_arch,
        )
