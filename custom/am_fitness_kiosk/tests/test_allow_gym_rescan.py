from datetime import timedelta
from threading import Event, Thread
from unittest.mock import patch
import uuid

from psycopg2.errors import SerializationFailure

from odoo import SUPERUSER_ID, api, fields
from odoo.exceptions import UserError
from odoo.service import model as service_model
from odoo.tests.common import TransactionCase, tagged

from ..controllers.main import FitnessKioskController
from .test_allow_gym_grant import TestAllowGymGrant


@tagged("post_install", "-at_install")
class TestAllowGymRescan(TestAllowGymGrant):
    def _create_granted_r1(self):
        checkin, booking = self._create_r1()
        self._as_authorized_staff(checkin)._grant_allow_gym_locked(checkin.version)
        checkin.invalidate_recordset()
        return checkin, booking

    def _rescan(self, request_id, scan_at=None):
        return self._orchestrator().submit_kiosk_scan(
            self.member,
            self.branch,
            request_id=request_id,
            scan_at=scan_at or fields.Datetime.now(),
        )

    def test_rescan_alias_lookup_has_a_usable_gin_index(self):
        checkin, _booking = self._create_granted_r1()
        alias = "03b64750-4712-46cd-82b5-a8bc23e55116"
        checkin._write_lifecycle_values({"rescan_request_aliases": [alias]})

        self.env.cr.execute(
            "SELECT indexdef FROM pg_indexes WHERE indexname = %s",
            ["member_checkin_rescan_aliases_gin_idx"],
        )
        index_row = self.env.cr.fetchone()
        self.assertTrue(index_row)
        self.assertIn("USING gin", index_row[0])

        self.env.cr.execute("SET LOCAL enable_seqscan = off")
        self.env.cr.execute(
            """
            EXPLAIN (COSTS OFF)
            SELECT id
              FROM member_checkin
             WHERE rescan_request_aliases @> jsonb_build_array(%s::text)
            """,
            [alias],
        )
        plan = "\n".join(row[0] for row in self.env.cr.fetchall())
        self.assertIn("member_checkin_rescan_aliases_gin_idx", plan)

    def test_rescan_alias_reuse_is_rejected_across_member_and_branch(self):
        checkin, _booking = self._create_granted_r1()
        alias = "65a7362e-a44a-426a-9d84-33c878c80219"
        checkin._write_lifecycle_values({"rescan_request_aliases": [alias]})
        other_branch = self.env["res.company"].create(
            {"name": "Alias Other Branch", "company_registry": "ALIAS-OTHER"}
        )
        other_member = self.env["res.partner"].create(
            {
                "name": "Alias Other Member",
                "membership": "ALIAS-OTHER-MEMBER",
                "branch_code": other_branch.company_registry,
                "home_branch_code": other_branch.company_registry,
                "customer_rank": 1,
            }
        )

        result = self.env["member.checkin"].submit_kiosk_scan(
            other_member,
            other_branch,
            request_id=alias,
            scan_at=fields.Datetime.now(),
        )

        self.assertEqual(result["status"], "rejected")
        self.assertFalse(result["checkin_id"])
        self.assertEqual(
            self.env["member.checkin"].search_count(
                [("partner_id", "=", other_member.id)]
            ),
            0,
        )

    def test_public_retry_marker_ignores_client_spoofing(self):
        controller = FitnessKioskController()
        environ = {}
        client_kwargs = {
            "request_id": "cd4e3831-5fa8-421d-a094-d0220d0cc8ae",
            "_kiosk_serialization_retry": True,
            "_kiosk_retry_started_at": "2000-01-01 00:00:00",
            "_kiosk_retry_marker": {"candidate_checkin_id": 999999},
        }

        first = controller._prepare_action_checkin_retry(
            client_kwargs, environ=environ
        )
        second = controller._prepare_action_checkin_retry(
            client_kwargs, environ=environ
        )

        self.assertFalse(first["_kiosk_serialization_retry"])
        self.assertNotIn("candidate_checkin_id", first["_kiosk_retry_marker"])
        self.assertTrue(second["_kiosk_serialization_retry"])
        self.assertNotIn("_kiosk_retry_started_at", first)
        self.assertIs(
            second["_kiosk_retry_marker"], first["_kiosk_retry_marker"]
        )

    def test_public_dispatch_propagates_serialization_for_odoo_retry(self):
        class FailingPartnerModel:
            def action_check_in(self, *args, **kwargs):
                raise SerializationFailure("retry this request")

        with self.assertRaises(SerializationFailure):
            FitnessKioskController()._dispatch_public_partner_method(
                FailingPartnerModel(),
                "action_check_in",
                [
                    "kq.opaque",
                    0,
                    0,
                    "3803c142-ce17-43d2-9341-2074a593c5cf",
                ],
                {},
                environ={},
            )

    def test_successful_rescan_reuses_r1_and_consumes_only_after_gym_effect(self):
        checkin, booking = self._create_granted_r1()
        package_qty = self.gym_package.qty
        effects_before = self._domain_effect_counts()
        request_id = "4a077e7a-98c5-4bfd-8333-47a1fa287312"
        scan_at = fields.Datetime.now()

        result = self._rescan(request_id, scan_at)
        checkin.invalidate_recordset()

        self.assertEqual(result["checkin_id"], checkin.checkin_uuid)
        self.assertEqual(result["status"], "success")
        self.assertEqual(checkin.state, "success")
        self.assertEqual(checkin.checkin_type, "gym")
        self.assertEqual(checkin.result_code, "GYM_CHECKIN_SUCCESS")
        self.assertEqual(checkin.origin_block_code, "R1_CLASS_LATE")
        self.assertEqual(checkin.allow_gym_state, "consumed")
        self.assertEqual(checkin.rescan_request_id, request_id)
        self.assertEqual(checkin.rescan_at, scan_at)
        self.assertGreaterEqual(checkin.allow_gym_consumed_at, scan_at)
        self.assertEqual(checkin.completed_at, checkin.allow_gym_consumed_at)
        self.assertEqual(checkin.service_package_id, self.gym_package)
        self.assertEqual(checkin.gym_entry_log_id.service_package_id, self.gym_package)
        self.assertEqual(len(checkin.package_usage_ids), 1)
        self.assertEqual(
            checkin.package_usage_ids.service_package_id, self.gym_package
        )
        self.assertEqual(booking.state, "booked")
        self.assertFalse(booking.member_check_in_time)
        self.assertEqual(self.gym_package.qty, package_qty - 1)
        effects_after = self._domain_effect_counts()
        self.assertEqual(effects_after["gym_usage"], effects_before["gym_usage"] + 1)
        self.assertEqual(effects_after["package_usage"], effects_before["package_usage"] + 1)
        self.assertEqual(effects_after["entry_log"], effects_before["entry_log"] + 1)
        self.assertEqual(
            self.env["member.checkin"].search_count(
                [("partner_id", "=", self.member.id)]
            ),
            1,
        )

    def test_same_rescan_uuid_byte_identically_replays_without_duplicate_effects(self):
        checkin, _booking = self._create_granted_r1()
        request_id = "31d2d405-00ad-4786-840e-c62273abdd50"

        first = self._rescan(request_id)
        effects_after_first = self._domain_effect_counts()
        qty_after_first = self.gym_package.qty
        replay = self._rescan(
            request_id, fields.Datetime.now() + timedelta(minutes=1)
        )

        self.assertEqual(replay, first)
        self.assertEqual(replay["checkin_id"], checkin.checkin_uuid)
        self.assertEqual(self._domain_effect_counts(), effects_after_first)
        self.assertEqual(self.gym_package.qty, qty_after_first)

    def test_rescan_at_exact_expiry_boundary_remains_consumable(self):
        checkin, _booking = self._create_granted_r1()

        result = self._rescan(
            "56370a6a-3fdb-4bc3-8772-1f8505f5f431",
            checkin.allow_gym_expires_at,
        )
        checkin.invalidate_recordset()

        self.assertEqual(result["status"], "success")
        self.assertEqual(checkin.allow_gym_state, "consumed")

    def test_expired_grant_is_expired_in_place_without_fallthrough(self):
        checkin, booking = self._create_granted_r1()
        scan_at = fields.Datetime.now()
        checkin._write_lifecycle_values(
            {"allow_gym_expires_at": scan_at - timedelta(microseconds=1)}
        )
        effects_before = self._domain_effect_counts()

        request_id = "66b96cb1-1980-4f1e-ac84-57053da5f16f"
        result = self._rescan(request_id, scan_at)
        checkin.invalidate_recordset()

        self.assertEqual(result["checkin_id"], checkin.checkin_uuid)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(checkin.state, "blocked")
        self.assertEqual(checkin.checkin_type, "class")
        self.assertEqual(checkin.allow_gym_state, "expired")
        self.assertEqual(checkin.rescan_request_id, request_id)
        self.assertEqual(checkin.rescan_at, scan_at)
        self.assertFalse(checkin.completed_at)
        self.assertEqual(booking.state, "booked")
        self.assertEqual(self._domain_effect_counts(), effects_before)
        self.assertEqual(
            self.env["member.checkin"].search_count(
                [("partner_id", "=", self.member.id)]
            ),
            1,
        )

        replay = self._rescan(request_id, scan_at + timedelta(minutes=1))
        self.assertEqual(replay, result)
        self.assertEqual(self._domain_effect_counts(), effects_before)
        self.assertEqual(
            self.env["member.checkin"].search_count(
                [("partner_id", "=", self.member.id)]
            ),
            1,
        )

    def test_rescan_uses_physical_time_across_local_day_boundary(self):
        checkin, _booking = self._create_granted_r1()
        local_day = fields.Date.today()
        original_scan_at = fields.Datetime.from_string(
            "%s 15:30:00" % (local_day - timedelta(days=1))
        )
        rescan_at = original_scan_at + timedelta(hours=1)
        checkin._write_lifecycle_values(
            {
                "checkin_time": original_scan_at,
                "first_scan_at": original_scan_at,
                "allow_gym_expires_at": rescan_at + timedelta(minutes=10),
            }
        )

        result = self._rescan(
            "56d19463-dbad-4114-b33f-cd931ef6ad97", rescan_at
        )
        checkin.invalidate_recordset()
        gym_usage = self.env["gym.usage"].search(
            [("partner_id", "=", self.member.id)]
        ).ensure_one()
        package_usage = gym_usage.package_usage_id

        self.assertEqual(result["status"], "success")
        self.assertEqual(checkin.checkin_time, original_scan_at)
        self.assertEqual(checkin.first_scan_at, original_scan_at)
        self.assertEqual(checkin.rescan_at, rescan_at)
        self.assertEqual(checkin.gym_entry_log_id.entry_time, rescan_at)
        self.assertEqual(gym_usage.create_date, rescan_at)
        self.assertEqual(package_usage.start_datetime, rescan_at)
        self.assertEqual(
            package_usage.deduction_date,
            local_day,
        )


@tagged("post_install", "-at_install")
class TestAllowGymRescanConcurrency(TransactionCase):
    def _create_committed_grant(self):
        unique = uuid.uuid4().hex
        with self.registry.cursor() as cursor:
            env = api.Environment(cursor, SUPERUSER_ID, {})
            branch = env.company
            member = env["res.partner"].create(
                {
                    "name": "Concurrent Rescan Member %s" % unique,
                    "membership": "RESCAN-RACE-%s" % unique,
                    "branch_code": branch.company_registry,
                    "home_branch_code": branch.company_registry,
                    "customer_rank": 1,
                    "tz": "UTC",
                }
            )
            product = env["product.product"].create(
                {
                    "name": "Concurrent Rescan Package %s" % unique,
                    "detailed_type": "service",
                    "am_type": "service",
                    "division": "fitness",
                    "class_period_type": "normal",
                    "package_qty": 3,
                    "qty_unit": "entry",
                }
            )
            today = fields.Date.today()
            package = env["service.package"].create(
                {
                    "partner_id": member.id,
                    "product_id": product.id,
                    "state": "valid",
                    "purchased_qty": 3,
                    "qty": 3,
                    "start_date": today - timedelta(days=1),
                    "expiry_date": today + timedelta(days=30),
                    "class_period_type": "normal",
                    "usage_branch_ids": [(6, 0, branch.ids)],
                }
            )
            now = fields.Datetime.now()
            checkin = env["member.checkin"].create(
                {
                    "partner_id": member.id,
                    "company_id": branch.id,
                    "checkin_time": now,
                    "first_scan_at": now,
                    "state": "waiting_rescan",
                    "checkin_type": "gym",
                    "result_code": "R1_CLASS_LATE",
                    "origin_block_code": "R1_CLASS_LATE",
                    "allow_gym_state": "granted",
                    "allow_gym_package_id": package.id,
                    "allow_gym_granted_at": now,
                    "allow_gym_expires_at": now + timedelta(minutes=10),
                    "version": 2,
                }
            )
            fixture = {
                "branch_id": branch.id,
                "member_id": member.id,
                "product_id": product.id,
                "package_id": package.id,
                "checkin_id": checkin.id,
                "checkin_uuid": checkin.checkin_uuid,
            }
            cursor.commit()
        return fixture

    def _cleanup_committed_grant(self, fixture):
        with self.registry.cursor() as cursor:
            env = api.Environment(cursor, SUPERUSER_ID, {})
            member_domain = [("partner_id", "=", fixture["member_id"])]
            env["gym.entry.log"].search(member_domain).unlink()
            env["gym.usage"].search(member_domain).unlink()
            cursor.execute(
                "DELETE FROM member_checkin_alert WHERE checkin_id IN "
                "(SELECT id FROM member_checkin WHERE partner_id = %s)",
                [fixture["member_id"]],
            )
            cursor.execute(
                "DELETE FROM member_checkin WHERE partner_id = %s",
                [fixture["member_id"]],
            )
            cursor.execute(
                "DELETE FROM package_usage WHERE partner_id = %s",
                [fixture["member_id"]],
            )
            env["service.package"].browse(fixture["package_id"]).unlink()
            env["res.partner"].browse(fixture["member_id"]).unlink()
            env["product.product"].browse(fixture["product_id"]).unlink()
            cursor.commit()

    def test_different_concurrent_rescan_uuids_consume_one_grant_once(self):
        fixture = self._create_committed_grant()
        first_locked = Event()
        second_waiting = Event()
        release_first = Event()
        outcomes = {}
        errors = []
        model_type = type(self.env["member.checkin"])
        original_lock = model_type._lock_for_update
        original_member_lock = model_type._lock_allow_gym_member_branch

        def coordinated_member_lock(record, member, branch):
            if record.env.context.get("task9_second_rescan"):
                second_waiting.set()
            return original_member_lock(record, member, branch)

        def coordinated_lock(record):
            result = original_lock(record)
            if (
                record.env.context.get("task9_first_rescan")
                and not first_locked.is_set()
            ):
                first_locked.set()
                release_first.wait(5)
            return result

        def submit(request_id, context_flag):
            try:
                with self.registry.cursor() as cursor:
                    env = api.Environment(
                        cursor, SUPERUSER_ID, {context_flag: True}
                    )
                    branch = env["res.company"].browse(fixture["branch_id"])
                    member = env["res.partner"].browse(fixture["member_id"])
                    shared_scan_at = fields.Datetime.from_string(
                        "2026-07-15 10:00:00"
                    )
                    request_environ = {}
                    controller = FitnessKioskController()

                    def dispatch():
                        trusted = controller._prepare_action_checkin_retry(
                            {"request_id": request_id},
                            environ=request_environ,
                        )
                        return env["member.checkin"].with_context(
                            _am_fitness_kiosk_serialization_retry=trusted[
                                "_kiosk_serialization_retry"
                            ],
                            _am_fitness_kiosk_retry_marker=trusted[
                                "_kiosk_retry_marker"
                            ],
                        ).submit_kiosk_scan(
                            member,
                            branch,
                            request_id=request_id,
                            scan_at=shared_scan_at,
                        )

                    result = service_model.retrying(
                        dispatch,
                        env,
                    )
                    outcomes[request_id] = result
            except Exception as error:  # pragma: no cover - assertion reports it
                errors.append(error)

        try:
            with patch.object(
                model_type,
                "_lock_allow_gym_member_branch",
                coordinated_member_lock,
            ), patch.object(model_type, "_lock_for_update", coordinated_lock):
                first_request_id = str(uuid.uuid4())
                second_request_id = str(uuid.uuid4())
                first = Thread(
                    target=submit,
                    args=(
                        first_request_id,
                        "task9_first_rescan",
                    ),
                )
                second = Thread(
                    target=submit,
                    args=(
                        second_request_id,
                        "task9_second_rescan",
                    ),
                )
                first.start()
                self.assertTrue(first_locked.wait(5), errors)
                second.start()
                self.assertTrue(second_waiting.wait(5))
                release_first.set()
                first.join(10)
                second.join(10)

            self.assertFalse(first.is_alive())
            self.assertFalse(second.is_alive())
            self.assertFalse(errors, errors)
            self.assertEqual(len(outcomes), 2)
            self.assertEqual(
                {item["status"] for item in outcomes.values()}, {"success"}
            )
            self.assertEqual(
                {item["checkin_id"] for item in outcomes.values()},
                {fixture["checkin_uuid"]},
                outcomes,
            )

            with self.registry.cursor() as cursor:
                env = api.Environment(cursor, SUPERUSER_ID, {})
                checkin = env["member.checkin"].browse(fixture["checkin_id"])
                member_domain = [("partner_id", "=", fixture["member_id"])]
                self.assertEqual(checkin.state, "success")
                self.assertEqual(checkin.allow_gym_state, "consumed")
                all_request_ids = {
                    checkin.rescan_request_id,
                    *(checkin.rescan_request_aliases or []),
                }
                self.assertEqual(
                    all_request_ids, {first_request_id, second_request_id}
                )
                self.assertEqual(env["gym.usage"].search_count(member_domain), 1)
                self.assertEqual(
                    env["gym.entry.log"].search_count(member_domain), 1
                )
                self.assertEqual(
                    env["package.usage"].search_count(member_domain), 1
                )
                self.assertEqual(
                    env["member.checkin"].search_count(member_domain), 1
                )

                effects_before_retry = (
                    env["gym.usage"].search_count(member_domain),
                    env["package.usage"].search_count(member_domain),
                    env["gym.entry.log"].search_count(member_domain),
                )
                replay = env["member.checkin"].submit_kiosk_scan(
                    env["res.partner"].browse(fixture["member_id"]),
                    env["res.company"].browse(fixture["branch_id"]),
                    request_id=second_request_id,
                    scan_at=fields.Datetime.now(),
                )
                self.assertEqual(replay, outcomes[second_request_id])
                self.assertEqual(
                    effects_before_retry,
                    (
                        env["gym.usage"].search_count(member_domain),
                        env["package.usage"].search_count(member_domain),
                        env["gym.entry.log"].search_count(member_domain),
                    ),
                )

                package = env["service.package"].browse(fixture["package_id"])
                package.qty = 0
                third_request_id = str(uuid.uuid4())
                third_environ = {}
                third_marker = FitnessKioskController()._prepare_action_checkin_retry(
                    {"request_id": third_request_id}, environ=third_environ
                )
                third = env["member.checkin"].with_context(
                    _am_fitness_kiosk_serialization_retry=third_marker[
                        "_kiosk_serialization_retry"
                    ],
                    _am_fitness_kiosk_retry_marker=third_marker[
                        "_kiosk_retry_marker"
                    ],
                ).submit_kiosk_scan(
                    env["res.partner"].browse(fixture["member_id"]),
                    env["res.company"].browse(fixture["branch_id"]),
                    request_id=third_request_id,
                    scan_at=fields.Datetime.now(),
                )
                self.assertNotEqual(third["checkin_id"], fixture["checkin_uuid"])
                self.assertEqual(third["status"], "failed")
        finally:
            release_first.set()
            self._cleanup_committed_grant(fixture)


@tagged("post_install", "-at_install")
class TestAllowGymRescanFailures(TestAllowGymRescan):
    def _assert_unusable_package_rescan_fails(
        self, request_id, field_name, field_value
    ):
        checkin, booking = self._create_granted_r1()
        self.gym_package[field_name] = field_value
        effects_before = self._domain_effect_counts()
        qty_before = self.gym_package.qty

        result = self._rescan(request_id)
        checkin.invalidate_recordset()

        self.assertEqual(result["checkin_id"], checkin.checkin_uuid)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(
            checkin.result_code, "PACKAGE_NOT_ELIGIBLE_FOR_BRANCH"
        )
        self.assertEqual(checkin.allow_gym_state, "cancelled")
        self.assertEqual(checkin.rescan_request_id, request_id)
        self.assertFalse(checkin.allow_gym_consumed_at)
        self.assertFalse(checkin.completed_at)
        self.assertEqual(booking.state, "booked")
        self.assertEqual(self._domain_effect_counts(), effects_before)
        self.assertEqual(self.gym_package.qty, qty_before)

    def test_rescan_revalidates_package_status_after_grant(self):
        self._assert_unusable_package_rescan_fails(
            "37cf7c07-b7ec-4219-a8fe-72c189712e5d", "state", "expired"
        )

    def test_rescan_revalidates_package_quantity_after_grant(self):
        self._assert_unusable_package_rescan_fails(
            "a99d6f7a-1542-4ac9-a3cb-5c43b13d3dd2", "qty", 0
        )

    def test_rescan_revalidates_branch_and_persists_safe_failure(self):
        checkin, booking = self._create_granted_r1()
        other_branch = self.env["res.company"].create(
            {"name": "Rescan Invalid Branch", "company_registry": "RESCAN-NO"}
        )
        self.gym_package.usage_branch_ids = [(6, 0, other_branch.ids)]
        effects_before = self._domain_effect_counts()
        qty_before = self.gym_package.qty
        request_id = "f2ba2cdd-79d6-40cf-8500-2d17314b7611"

        first = self._rescan(request_id)
        checkin.invalidate_recordset()

        self.assertEqual(first["checkin_id"], checkin.checkin_uuid)
        self.assertEqual(first["status"], "failed")
        self.assertEqual(checkin.state, "failed")
        self.assertEqual(checkin.checkin_type, "gym")
        self.assertEqual(
            checkin.result_code, "PACKAGE_NOT_ELIGIBLE_FOR_BRANCH"
        )
        self.assertEqual(checkin.origin_block_code, "R1_CLASS_LATE")
        self.assertEqual(checkin.allow_gym_state, "cancelled")
        self.assertEqual(checkin.rescan_request_id, request_id)
        self.assertTrue(checkin.rescan_at)
        self.assertFalse(checkin.allow_gym_consumed_at)
        self.assertFalse(checkin.completed_at)
        self.assertEqual(booking.state, "booked")
        self.assertEqual(self._domain_effect_counts(), effects_before)
        self.assertEqual(self.gym_package.qty, qty_before)

        self.gym_package.usage_branch_ids = [(6, 0, self.branch.ids)]
        replay = self._rescan(request_id)
        self.assertEqual(replay, first)
        self.assertEqual(self._domain_effect_counts(), effects_before)
        self.assertEqual(self.gym_package.qty, qty_before)

    def test_unexpected_effect_error_rolls_back_rescan_and_grant_consumption(self):
        checkin, booking = self._create_granted_r1()
        model_type = type(self.env["member.checkin"])
        request_id = "ee3f66de-35a1-424f-b8cd-648822ca88e3"
        effects_before = self._domain_effect_counts()

        with patch.object(
            model_type,
            "_perform_gym_effect",
            side_effect=RuntimeError("infrastructure failure"),
        ):
            with self.assertRaisesRegex(RuntimeError, "infrastructure failure"):
                self._rescan(request_id)

        checkin.invalidate_recordset()
        self.assertEqual(checkin.state, "waiting_rescan")
        self.assertEqual(checkin.allow_gym_state, "granted")
        self.assertFalse(checkin.rescan_request_id)
        self.assertFalse(checkin.rescan_at)
        self.assertFalse(checkin.allow_gym_consumed_at)
        self.assertFalse(checkin.completed_at)
        self.assertEqual(booking.state, "booked")
        self.assertEqual(self._domain_effect_counts(), effects_before)

    def test_expected_effect_error_rolls_back_partial_effect_and_persists_retry(self):
        checkin, booking = self._create_granted_r1()
        model_type = type(self.env["member.checkin"])
        request_id = "607fb8a7-a7cc-4f99-9808-663f68231bbc"
        effects_before = self._domain_effect_counts()

        def partial_effect(record, package, scan_at=None):
            record.env["gym.entry.log"].create(
                {
                    "partner_id": record.partner_id.id,
                    "branch_id": record.company_id.id,
                    "service_package_id": package.id,
                    "entry_time": record.rescan_at,
                }
            )
            raise UserError("expected package rejection")

        with patch.object(
            model_type, "_perform_gym_effect", autospec=True
        ) as effect:
            effect.side_effect = partial_effect
            result = self._rescan(request_id)

        checkin.invalidate_recordset()
        self.assertEqual(result["checkin_id"], checkin.checkin_uuid)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(checkin.state, "failed")
        self.assertEqual(checkin.result_code, "CHECKIN_NOT_ALLOWED")
        self.assertEqual(checkin.allow_gym_state, "cancelled")
        self.assertEqual(checkin.rescan_request_id, request_id)
        self.assertTrue(checkin.rescan_at)
        self.assertFalse(checkin.allow_gym_consumed_at)
        self.assertFalse(checkin.completed_at)
        self.assertFalse(checkin.gym_entry_log_id)
        self.assertFalse(checkin.package_usage_ids)
        self.assertEqual(booking.state, "booked")
        self.assertEqual(self._domain_effect_counts(), effects_before)
