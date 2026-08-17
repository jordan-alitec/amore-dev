from datetime import timedelta
from threading import Event, Thread
from unittest.mock import patch
import uuid

from psycopg2.errors import SerializationFailure

from odoo import SUPERUSER_ID, api, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, tagged

from .test_r1_late_class import TestR1LateClass


@tagged("post_install", "-at_install")
class TestAllowGymGrant(TestR1LateClass):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.allow_gym_group = cls.env.ref("base.group_user")
        cls.authorized_user = cls.env["res.users"].create(
            {
                "name": "Allow Gym Staff",
                "login": "allow-gym-staff",
                "company_id": cls.branch.id,
                "company_ids": [(6, 0, cls.branch.ids)],
                "groups_id": [(6, 0, cls.allow_gym_group.ids)],
            }
        )
        cls.other_branch = cls.env["res.company"].create(
            {
                "name": "Allow Gym Other Branch",
                "company_registry": "ALLOW-GYM-OTHER",
            }
        )
        cls.no_capability_user = cls.env["res.users"].create(
            {
                "name": "Ordinary Kiosk Staff",
                "login": "ordinary-kiosk-staff",
                "company_id": cls.branch.id,
                "company_ids": [(6, 0, cls.branch.ids)],
                "groups_id": [(6, 0, [cls.env.ref("base.group_user").id])],
            }
        )
        cls.cross_branch_user = cls.env["res.users"].create(
            {
                "name": "Other Branch Allow Gym Staff",
                "login": "other-branch-allow-gym-staff",
                "company_id": cls.other_branch.id,
                "company_ids": [(6, 0, cls.other_branch.ids)],
                "groups_id": [(6, 0, cls.allow_gym_group.ids)],
            }
        )

    def _create_r1(self):
        scan_at = fields.Datetime.now()
        booking = self._create_class_booking(scan_at - timedelta(minutes=20))
        self._orchestrator().submit_kiosk_scan(
            self.member,
            self.branch,
            request_id=None,
            scan_at=scan_at,
        )
        return (
            self.env["member.checkin"].search(
                [("r1_class_booking_id", "=", booking.id)],
                order="id desc",
                limit=1,
            ),
            booking,
        )

    def _as_authorized_staff(self, checkin):
        return checkin.sudo().with_company(self.branch).with_context(
            monitor_actor_id=self.authorized_user.id
        )

    def _domain_effect_counts(self):
        member_domain = [("partner_id", "=", self.member.id)]
        return {
            "gym_usage": self.env["gym.usage"].search_count(member_domain),
            "package_usage": self.env["package.usage"].search_count(member_domain),
            "entry_log": self.env["gym.entry.log"].search_count(member_domain),
        }

    def test_sync_sequence_is_company_neutral_after_module_upgrade(self):
        sequence = self.env.ref("am_fitness_kiosk.seq_member_checkin_sync")

        self.assertFalse(sequence.company_id)

    def test_grant_transitions_only_current_r1_and_records_audit(self):
        checkin, booking = self._create_r1()
        original_version = checkin.version
        original_sequence = checkin.sync_sequence

        projection = self._as_authorized_staff(checkin)._grant_allow_gym_locked(
            original_version
        )
        checkin.invalidate_recordset()

        self.assertEqual(checkin.state, "waiting_rescan")
        self.assertEqual(checkin.checkin_type, "gym")
        self.assertEqual(checkin.result_code, "R1_CLASS_LATE")
        self.assertEqual(checkin.origin_block_code, "R1_CLASS_LATE")
        self.assertEqual(checkin.allow_gym_state, "granted")
        self.assertEqual(checkin.allow_gym_granted_by_id, self.authorized_user)
        self.assertTrue(checkin.allow_gym_granted_at)
        self.assertEqual(checkin.allow_gym_package_id, self.gym_package)
        self.assertEqual(
            checkin.allow_gym_expires_at,
            checkin.allow_gym_granted_at
            + timedelta(minutes=self.branch.kiosk_allow_gym_lifetime_minutes),
        )
        self.assertFalse(checkin.completed_at)
        self.assertEqual(booking.state, "booked")
        self.assertEqual(checkin.version, original_version + 1)
        self.assertGreater(checkin.sync_sequence, original_sequence)
        self.assertEqual(projection["state"], "waiting_rescan")
        self.assertEqual(projection["version"], checkin.version)

    def test_grant_rejects_stale_version_second_grant_and_normal_failure(self):
        checkin, _booking = self._create_r1()
        with self.assertRaises(UserError):
            self._as_authorized_staff(checkin)._grant_allow_gym_locked(
                checkin.version + 1
            )

        self._as_authorized_staff(checkin)._grant_allow_gym_locked(checkin.version)
        checkin.invalidate_recordset()
        with self.assertRaises(UserError):
            self._as_authorized_staff(checkin)._grant_allow_gym_locked(checkin.version)

        failed = self.env["member.checkin"].create(
            {
                "partner_id": self.member.id,
                "company_id": self.branch.id,
                "state": "failed",
                "checkin_type": "gym",
                "result_code": "CHECKIN_NOT_ALLOWED",
            }
        )
        with self.assertRaises(UserError):
            self._as_authorized_staff(failed)._grant_allow_gym_locked(failed.version)

    def test_grant_creates_no_attendance_or_usage_effect(self):
        checkin, booking = self._create_r1()
        effects_before = self._domain_effect_counts()
        package_qty = self.gym_package.qty

        self._as_authorized_staff(checkin)._grant_allow_gym_locked(checkin.version)

        self.assertEqual(self._domain_effect_counts(), effects_before)
        self.assertEqual(self.gym_package.qty, package_qty)
        self.assertEqual(booking.state, "booked")
        self.assertFalse(booking.member_check_in_time)
        self.assertFalse(booking.package_usage_id)

    def test_grant_requires_current_usable_package_for_r1_branch(self):
        checkin, _booking = self._create_r1()
        self.gym_package.usage_branch_ids = [(6, 0, self.other_branch.ids)]

        with self.assertRaisesRegex(
            UserError, "No gym package is eligible for this branch"
        ):
            self._as_authorized_staff(checkin)._grant_allow_gym_locked(checkin.version)

        self.assertEqual(checkin.state, "blocked")
        self.assertEqual(checkin.allow_gym_state, "none")

    def test_cancel_records_actor_and_returns_to_non_actionable_r1(self):
        checkin, booking = self._create_r1()
        self._as_authorized_staff(checkin)._grant_allow_gym_locked(checkin.version)
        checkin.invalidate_recordset()
        granted_version = checkin.version

        projection = self._as_authorized_staff(checkin)._cancel_allow_gym_locked(
            granted_version
        )
        checkin.invalidate_recordset()

        self.assertEqual(checkin.state, "blocked")
        self.assertEqual(checkin.checkin_type, "class")
        self.assertEqual(checkin.result_code, "R1_CLASS_LATE")
        self.assertEqual(checkin.origin_block_code, "R1_CLASS_LATE")
        self.assertEqual(checkin.allow_gym_state, "cancelled")
        self.assertEqual(checkin.allow_gym_cancelled_by_id, self.authorized_user)
        self.assertTrue(checkin.allow_gym_cancelled_at)
        self.assertFalse(checkin.completed_at)
        self.assertEqual(booking.state, "booked")
        self.assertEqual(projection["state"], "blocked")

        with self.assertRaises(UserError):
            self._as_authorized_staff(checkin)._cancel_allow_gym_locked(
                checkin.version
            )

    def test_cancel_rejects_stale_version(self):
        checkin, _booking = self._create_r1()
        self._as_authorized_staff(checkin)._grant_allow_gym_locked(checkin.version)
        checkin.invalidate_recordset()

        with self.assertRaises(UserError):
            self._as_authorized_staff(checkin)._cancel_allow_gym_locked(
                checkin.version + 1
            )

    def test_cancel_at_exact_expiry_boundary_remains_allowed(self):
        checkin, _booking = self._create_r1()
        self._as_authorized_staff(checkin)._grant_allow_gym_locked(checkin.version)
        checkin.invalidate_recordset()
        expiry = checkin.allow_gym_expires_at
        checkin_model = type(self.env["member.checkin"])

        with patch.object(
            checkin_model,
            "_allow_gym_server_now",
            return_value=expiry,
            create=True,
        ):
            projection = self._as_authorized_staff(
                checkin
            )._cancel_allow_gym_locked(checkin.version)

        checkin.invalidate_recordset()
        self.assertEqual(projection["state"], "blocked")
        self.assertEqual(checkin.allow_gym_state, "cancelled")
        self.assertEqual(checkin.allow_gym_cancelled_by_id, self.authorized_user)
        self.assertTrue(checkin.allow_gym_cancelled_at)

    def test_cancel_immediately_after_expiry_records_expiry_not_cancellation(self):
        checkin, _booking = self._create_r1()
        self._as_authorized_staff(checkin)._grant_allow_gym_locked(checkin.version)
        checkin.invalidate_recordset()
        expiry = checkin.allow_gym_expires_at
        checkin_model = type(self.env["member.checkin"])

        with patch.object(
            checkin_model,
            "_allow_gym_server_now",
            return_value=expiry + timedelta(microseconds=1),
            create=True,
        ):
            projection = self._as_authorized_staff(
                checkin
            )._cancel_allow_gym_locked(checkin.version)

        checkin.invalidate_recordset()
        self.assertEqual(projection["state"], "blocked")
        self.assertEqual(checkin.allow_gym_state, "expired")
        self.assertFalse(checkin.allow_gym_cancelled_by_id)
        self.assertFalse(checkin.allow_gym_cancelled_at)

    def test_expiry_is_strictly_after_boundary_and_idempotent(self):
        checkin, booking = self._create_r1()
        self._as_authorized_staff(checkin)._grant_allow_gym_locked(checkin.version)
        checkin.invalidate_recordset()
        expiry = checkin.allow_gym_expires_at
        granted_version = checkin.version
        granted_sequence = checkin.sync_sequence
        effects_before = self._domain_effect_counts()

        at_boundary = self.env["member.checkin"]._expire_allow_gym_grants(
            now=expiry
        )
        checkin.invalidate_recordset()
        self.assertEqual(at_boundary, 0)
        self.assertEqual(checkin.state, "waiting_rescan")
        self.assertEqual(checkin.version, granted_version)

        expired = self.env["member.checkin"]._expire_allow_gym_grants(
            now=expiry + timedelta(microseconds=1)
        )
        checkin.invalidate_recordset()
        self.assertEqual(expired, 1)
        self.assertEqual(checkin.state, "blocked")
        self.assertEqual(checkin.checkin_type, "class")
        self.assertEqual(checkin.allow_gym_state, "expired")
        self.assertEqual(checkin.result_code, "R1_CLASS_LATE")
        self.assertEqual(checkin.origin_block_code, "R1_CLASS_LATE")
        self.assertEqual(checkin.version, granted_version + 1)
        self.assertGreater(checkin.sync_sequence, granted_sequence)
        self.assertFalse(checkin.completed_at)
        self.assertEqual(booking.state, "booked")
        self.assertEqual(self._domain_effect_counts(), effects_before)

        self.assertEqual(
            self.env["member.checkin"]._expire_allow_gym_grants(
                now=expiry + timedelta(seconds=1)
            ),
            0,
        )
        checkin.invalidate_recordset()
        self.assertEqual(checkin.version, granted_version + 1)

    def test_expiry_processes_other_company_without_switching_or_sudo(self):
        checkin, _booking = self._create_r1()
        self._as_authorized_staff(checkin)._grant_allow_gym_locked(checkin.version)
        checkin.invalidate_recordset()

        count = self.env["member.checkin"].with_company(
            self.other_branch
        )._expire_allow_gym_grants(
            now=checkin.allow_gym_expires_at + timedelta(seconds=1)
        )

        self.assertEqual(count, 1)
        checkin.invalidate_recordset()
        self.assertEqual(checkin.allow_gym_state, "expired")


@tagged("post_install", "-at_install")
class TestAllowGymCancelExpiryConcurrency(TransactionCase):
    def _create_committed_grant(self):
        unique = uuid.uuid4().hex
        with self.registry.cursor() as cursor:
            env = api.Environment(cursor, SUPERUSER_ID, {})
            branch = env.company
            member = env["res.partner"].create(
                {
                    "name": "Allow Gym Race Member %s" % unique,
                    "membership": "ALLOW-RACE-%s" % unique,
                    "customer_rank": 1,
                }
            )
            group = env.ref("base.group_user")
            user = env["res.users"].create(
                {
                    "name": "Allow Gym Race Staff %s" % unique,
                    "login": "allow-gym-race-%s" % unique,
                    "company_id": branch.id,
                    "company_ids": [(6, 0, branch.ids)],
                    "groups_id": [(6, 0, group.ids)],
                }
            )
            checkin = env["member.checkin"].create(
                {
                    "partner_id": member.id,
                    "company_id": branch.id,
                    "state": "waiting_rescan",
                    "checkin_type": "gym",
                    "result_code": "R1_CLASS_LATE",
                    "origin_block_code": "R1_CLASS_LATE",
                    "allow_gym_state": "granted",
                    "allow_gym_expires_at": fields.Datetime.now()
                    - timedelta(seconds=1),
                    "version": 2,
                }
            )
            fixture = {
                "branch_id": branch.id,
                "member_id": member.id,
                "user_id": user.id,
                "staff_partner_id": user.partner_id.id,
                "staff_login": user.login,
                "member_membership": member.membership,
                "checkin_id": checkin.id,
                "version": checkin.version,
                "sync_sequence": checkin.sync_sequence,
            }
            cursor.commit()
        return fixture

    def _cleanup_committed_grant(self, fixture):
        with self.registry.cursor() as cursor:
            env = api.Environment(cursor, SUPERUSER_ID, {})
            cursor.execute(
                "DELETE FROM member_checkin_alert WHERE checkin_id = %s",
                [fixture["checkin_id"]],
            )
            cursor.execute(
                "DELETE FROM member_checkin WHERE id = %s",
                [fixture["checkin_id"]],
            )
            env["res.users"].browse(fixture["user_id"]).unlink()
            staff_partner = env["res.partner"].browse(
                fixture["staff_partner_id"]
            ).exists()
            if staff_partner:
                staff_partner.unlink()
            env["res.partner"].browse(fixture["member_id"]).unlink()
            cursor.commit()

    def test_overdue_cancel_contending_with_cron_can_only_expire_once(self):
        fixture = self._create_committed_grant()
        cancel_locked = Event()
        release_cancel = Event()
        expiry_started = Event()
        expiry_finished = Event()
        outcomes = {}
        errors = []
        checkin_model = type(self.env["member.checkin"])
        original_lock = checkin_model._lock_for_update

        def coordinated_lock(record):
            result = original_lock(record)
            if (
                record.env.context.get("test_pause_overdue_cancel")
                and not cancel_locked.is_set()
            ):
                cancel_locked.set()
                release_cancel.wait(5)
            return result

        def cancel_grant():
            try:
                with self.registry.cursor() as cursor:
                    env = api.Environment(
                        cursor,
                        fixture["user_id"],
                        {"allowed_company_ids": [fixture["branch_id"]]},
                    )
                    checkin = env["member.checkin"].sudo().browse(
                        fixture["checkin_id"]
                    ).with_context(
                        test_pause_overdue_cancel=True,
                        monitor_actor_id=fixture["user_id"],
                    )
                    outcomes["cancel"] = checkin._cancel_allow_gym_locked(
                        fixture["version"]
                    )
                    cursor.commit()
            except BaseException as error:
                errors.append(error)
                cancel_locked.set()

        def expire_grant():
            cancel_locked.wait(5)
            expiry_started.set()
            try:
                with self.registry.cursor() as cursor:
                    env = api.Environment(cursor, SUPERUSER_ID, {})
                    outcomes["expiry"] = env[
                        "member.checkin"
                    ]._expire_allow_gym_grants()
                    cursor.commit()
            except SerializationFailure:
                outcomes["expiry_serialized"] = True
                with self.registry.cursor() as retry_cursor:
                    retry_env = api.Environment(
                        retry_cursor, SUPERUSER_ID, {}
                    )
                    outcomes["expiry_retry"] = retry_env[
                        "member.checkin"
                    ]._expire_allow_gym_grants()
                    retry_cursor.commit()
            except BaseException as error:
                errors.append(error)
            finally:
                expiry_finished.set()

        try:
            with patch.object(
                checkin_model, "_lock_for_update", coordinated_lock
            ):
                cancel_thread = Thread(target=cancel_grant)
                expiry_thread = Thread(target=expire_grant)
                cancel_thread.start()
                self.assertTrue(cancel_locked.wait(5))
                expiry_thread.start()
                self.assertTrue(expiry_started.wait(5))
                self.assertFalse(
                    expiry_finished.wait(0.25),
                    "expiry did not contend on the cancellation row lock",
                )
                release_cancel.set()
                cancel_thread.join(5)
                expiry_thread.join(5)

            self.assertFalse(cancel_thread.is_alive())
            self.assertFalse(expiry_thread.is_alive())
            self.assertFalse(errors, errors)
            self.assertTrue(outcomes.get("expiry_serialized"))
            self.assertEqual(outcomes.get("expiry_retry"), 0)

            with self.registry.cursor() as cursor:
                env = api.Environment(cursor, SUPERUSER_ID, {})
                checkin = env["member.checkin"].browse(
                    fixture["checkin_id"]
                )
                self.assertEqual(checkin.state, "blocked")
                self.assertEqual(checkin.allow_gym_state, "expired")
                self.assertFalse(checkin.allow_gym_cancelled_by_id)
                self.assertFalse(checkin.allow_gym_cancelled_at)
                self.assertEqual(checkin.version, fixture["version"] + 1)
                self.assertGreater(
                    checkin.sync_sequence, fixture["sync_sequence"]
                )
        finally:
            release_cancel.set()
            self._cleanup_committed_grant(fixture)

        with self.registry.cursor() as cursor:
            env = api.Environment(cursor, SUPERUSER_ID, {})
            self.assertFalse(
                env["member.checkin"].browse(fixture["checkin_id"]).exists()
            )
            self.assertFalse(
                env["res.users"].browse(fixture["user_id"]).exists()
            )
            self.assertFalse(
                env["res.users"].search(
                    [("login", "=", fixture["staff_login"])]
                )
            )
            self.assertFalse(
                env["res.partner"].browse(fixture["member_id"]).exists()
            )
            self.assertFalse(
                env["res.partner"].browse(
                    fixture["staff_partner_id"]
                ).exists()
            )
            self.assertFalse(
                env["res.partner"].search(
                    [("membership", "=", fixture["member_membership"])]
                )
            )
