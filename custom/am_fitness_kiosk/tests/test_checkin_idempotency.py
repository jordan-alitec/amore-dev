import traceback
import uuid
from pathlib import Path
from threading import Event, Thread
from unittest.mock import patch

from psycopg2 import IntegrityError

from odoo import SUPERUSER_ID, api, fields
from odoo.tests.common import TransactionCase, tagged

from .test_checkin_baseline import TestCheckinBaseline


@tagged("post_install", "-at_install")
class TestCheckinIdempotency(TestCheckinBaseline):
    def _orchestrator(self):
        return self.env["member.checkin"].with_context(
            am_fitness_kiosk_company_id=self.branch.id,
            am_fitness_kiosk_company_registry=self.branch.company_registry,
        )

    def _submit(self, request_id, member=None, branch=None):
        return self._orchestrator().submit_kiosk_scan(
            member or self.member,
            branch or self.branch,
            request_id=request_id,
        )

    def test_retry_replays_one_checkin_and_one_canonical_gym_effect(self):
        request_id = "a22343c6-cf7b-48de-a367-1c176632da28"
        initial_qty = self.gym_package.qty

        first = self._submit(request_id)
        replay = self._submit(request_id)

        checkins = self.env["member.checkin"].search(
            [("request_id", "=", request_id)]
        )
        gym_usages = self.env["gym.usage"].search(
            [("partner_id", "=", self.member.id)]
        )
        entry_logs = self.env["gym.entry.log"].search(
            [("partner_id", "=", self.member.id)]
        )
        package_usages = self.env["package.usage"].search(
            [("service_package_id", "=", self.gym_package.id)]
        )

        self.assertEqual(replay, first)
        self.assertEqual(len(checkins), 1)
        self.assertEqual(len(gym_usages), 1)
        self.assertEqual(len(entry_logs), 1)
        self.assertEqual(len(package_usages), 1)
        self.assertEqual(self.gym_package.qty, initial_qty - 1)

    def test_public_retry_replays_the_original_legacy_projection(self):
        request_id = "e4dd53b2-c5bd-4fd4-b34f-a167125d7d96"

        first = self.kiosk_model.action_check_in(
            self.member.membership, 1.3521, 103.8198, request_id=request_id
        )
        replay = self.kiosk_model.action_check_in(
            self.member.membership, 1.3521, 103.8198, request_id=request_id
        )

        self.assertEqual(replay, first)
        self.assertTrue(first["success"])
        self.assertEqual(
            self.env["member.checkin"].search_count(
                [("request_id", "=", request_id)]
            ),
            1,
        )

    def test_failed_public_retry_ignores_later_eligibility_changes(self):
        request_id = "4d4dd17c-420b-4318-bafb-769decc41727"
        self.gym_package.state = "expired"

        first = self.kiosk_model.action_check_in(
            self.member.membership, 1.3521, 103.8198, request_id=request_id
        )
        checkin = self.env["member.checkin"].search(
            [("request_id", "=", request_id)]
        ).ensure_one()
        initial_effect_counts = (
            self.env["gym.usage"].search_count(
                [("partner_id", "=", self.member.id)]
            ),
            self.env["gym.entry.log"].search_count(
                [("partner_id", "=", self.member.id)]
            ),
            self.env["package.usage"].search_count(
                [("partner_id", "=", self.member.id)]
            ),
        )

        self.gym_package.state = "valid"
        replay = self.kiosk_model.action_check_in(
            self.member.membership, 1.3521, 103.8198, request_id=request_id
        )

        expected = {
            "success": False,
            "error": "No valid gym package available",
            "result": None,
        }
        self.assertEqual(first, expected)
        self.assertEqual(replay, expected)
        self.assertEqual(checkin.state, "failed")
        self.assertEqual(checkin.checkin_type, "gym")
        self.assertEqual(checkin.result_code, "CHECKIN_NOT_ALLOWED")
        self.assertEqual(
            (
                self.env["gym.usage"].search_count(
                    [("partner_id", "=", self.member.id)]
                ),
                self.env["gym.entry.log"].search_count(
                    [("partner_id", "=", self.member.id)]
                ),
                self.env["package.usage"].search_count(
                    [("partner_id", "=", self.member.id)]
                ),
            ),
            initial_effect_counts,
        )

    def test_failed_direct_retry_stays_generic_and_three_key(self):
        request_id = "87596b5e-b545-4673-a198-430df2fe682b"
        self.gym_package.state = "expired"

        first = self._submit(request_id)
        self.gym_package.state = "valid"
        replay = self._submit(request_id)

        self.assertEqual(
            first,
            {
                "checkin_id": first["checkin_id"],
                "status": "failed",
                "message": "Check-in is not allowed.",
            },
        )
        self.assertEqual(replay, first)
        self.assertEqual(set(replay), {"checkin_id", "status", "message"})

    def test_request_uuid_reuse_for_another_member_is_safely_rejected(self):
        request_id = "591e9d41-fdd6-4326-86a5-2aeb2f933a6e"
        other_member = self.env["res.partner"].create(
            {
                "name": "Other Kiosk Member",
                "membership": "KBB-OTHER-IDEMPOTENCY",
                "branch_code": self.branch.company_registry,
                "home_branch_code": self.branch.company_registry,
                "customer_rank": 1,
            }
        )
        first = self._submit(request_id)

        rejected = self._submit(request_id, member=other_member)

        self.assertEqual(first["status"], "success")
        self.assertEqual(
            rejected,
            {
                "checkin_id": False,
                "status": "rejected",
                "message": "This kiosk request cannot be replayed.",
            },
        )
        self.assertFalse(
            self.env["member.checkin"].search(
                [("partner_id", "=", other_member.id)]
            )
        )

    def test_request_uuid_reuse_for_another_branch_is_safely_rejected(self):
        request_id = "35ab390c-bdd5-41df-bec0-e03fa575bed0"
        other_branch = self.env["res.company"].create(
            {"name": "Other Kiosk Branch", "company_registry": "KBI"}
        )
        self.member.home_branch_code = other_branch.company_registry
        first = self._submit(request_id)

        rejected = self._submit(request_id, branch=other_branch)

        self.assertEqual(first["status"], "success")
        self.assertEqual(rejected["status"], "rejected")
        self.assertFalse(rejected["checkin_id"])
        self.assertEqual(
            self.env["member.checkin"].search_count(
                [("request_id", "=", request_id)]
            ),
            1,
        )

    def test_request_lookup_searches_initial_and_rescan_uuid_fields(self):
        request_id = "3cf07118-a031-4c1a-a454-293b80990c6e"
        checkin = self.env["member.checkin"].create(
            {
                "partner_id": self.member.id,
                "company_id": self.branch.id,
                "rescan_request_id": request_id,
            }
        )

        resolved = self._orchestrator()._resolve_existing_checkin_request(
            request_id, self.member, self.branch
        )

        self.assertEqual(resolved, checkin)

    def test_unique_race_rolls_back_savepoint_and_loads_winning_request(self):
        request_id = "5fdd075d-49eb-466e-be9b-c1ab362da678"
        winner = self.env["member.checkin"].create(
            {
                "partner_id": self.member.id,
                "company_id": self.branch.id,
                "request_id": request_id,
                "checkin_time": fields.Datetime.now(),
                "state": "success",
                "checkin_type": "gym",
                "result_code": "GYM_CHECKIN_SUCCESS",
            }
        )
        model_type = type(self.env["member.checkin"])

        with patch.object(
            model_type,
            "_resolve_existing_checkin_request",
            autospec=True,
            return_value=self.env["member.checkin"],
        ), patch.object(
            model_type,
            "_recover_winning_checkin_request",
            autospec=True,
            return_value=winner._kiosk_safe_projection(),
        ), patch.object(
            model_type,
            "create",
            autospec=True,
            side_effect=IntegrityError("duplicate request UUID"),
        ):
            result = self._submit(request_id)

        self.assertEqual(result, winner._kiosk_safe_projection())

    def test_two_cursor_unique_race_replays_winner_and_keeps_cursor_usable(self):
        request_id = str(uuid.uuid4())
        with self.registry.cursor() as setup_cursor:
            fixture_suffix = uuid.uuid4().hex
            branch_registry = "KBI-%s" % fixture_suffix[:8]
            setup_cursor.execute(
                """
                INSERT INTO res_partner (
                    name, company_registry, is_company, active,
                    create_uid, create_date, write_uid, write_date
                ) VALUES (%s, %s, true, true, 1, NOW(), 1, NOW())
                RETURNING id
                """,
                [
                    "Two-cursor Idempotency Branch %s" % fixture_suffix,
                    branch_registry,
                ],
            )
            branch_partner_id = setup_cursor.fetchone()[0]
            setup_cursor.execute(
                """
                SELECT EXISTS (
                    SELECT 1
                      FROM information_schema.columns
                     WHERE table_name = 'res_company'
                       AND column_name = 'po_lead'
                )
                """
            )
            optional_column = ", po_lead" if setup_cursor.fetchone()[0] else ""
            setup_cursor.execute(
                """
                INSERT INTO res_company (
                    name, partner_id, currency_id, layout_background,
                    fiscalyear_last_day, fiscalyear_last_month,
                    account_opening_date, currency_interval_unit,
                    security_lead%s,
                    create_uid, create_date, write_uid, write_date
                )
                SELECT %%s, %%s, currency_id, layout_background,
                       fiscalyear_last_day, fiscalyear_last_month,
                       account_opening_date, currency_interval_unit,
                       security_lead%s, 1, NOW(), 1, NOW()
                  FROM res_company
                 ORDER BY id
                 LIMIT 1
                RETURNING id
                """ % (optional_column, optional_column),
                [
                    "Two-cursor Idempotency Branch %s" % fixture_suffix,
                    branch_partner_id,
                ],
            )
            branch_id = setup_cursor.fetchone()[0]
            setup_cursor.execute(
                """
                INSERT INTO res_partner (
                    name, membership, branch_code, home_branch_code,
                    is_company, active, customer_rank,
                    create_uid, create_date, write_uid, write_date
                ) VALUES (
                    %s, %s, %s, %s, false, true, 1, 1, NOW(), 1, NOW()
                )
                RETURNING id
                """,
                [
                    "Two-cursor Idempotency Member",
                    "KBI-RACE-%s" % fixture_suffix,
                    branch_registry,
                    branch_registry,
                ],
            )
            member_id = setup_cursor.fetchone()[0]
            setup_cursor.commit()
        winner_created = Event()
        release_winner = Event()
        empty_lookup_observed = Event()
        duplicate_create_started = Event()
        contender_done = Event()
        outcome = {}
        errors = []

        def create_winner():
            try:
                with self.registry.cursor() as cursor:
                    now = fields.Datetime.now()
                    cursor.execute(
                        """
                        INSERT INTO member_checkin (
                            partner_id, company_id, request_id, checkin_uuid,
                            checkin_time, state, checkin_type, result_code,
                            completed_at, version, allow_gym_state,
                            create_uid, create_date, write_uid, write_date
                        ) VALUES (
                            %s, %s, %s, %s, %s, 'success', 'gym',
                            'GYM_CHECKIN_SUCCESS', %s, 1, 'none', 1, %s, 1, %s
                        ) RETURNING id
                        """,
                        [
                            member_id,
                            branch_id,
                            request_id,
                            str(uuid.uuid4()),
                            now,
                            now,
                            now,
                            now,
                        ],
                    )
                    outcome["winner_id"] = cursor.fetchone()[0]
                    cursor.execute(
                        "SELECT checkin_uuid FROM member_checkin WHERE id = %s",
                        [outcome["winner_id"]],
                    )
                    outcome["winner_uuid"] = cursor.fetchone()[0]
                    winner_created.set()
                    release_winner.wait(5)
                    cursor.commit()
            except BaseException as error:
                errors.append(error)
                outcome["winner_traceback"] = traceback.format_exc()
                winner_created.set()
                release_winner.set()

        def submit_contender():
            winner_created.wait(5)
            try:
                with self.registry.cursor() as cursor:
                    env = api.Environment(cursor, SUPERUSER_ID, {})
                    branch = env["res.company"].browse(branch_id)
                    member = env["res.partner"].browse(member_id)
                    model = env["member.checkin"]
                    model_type = type(model)
                    original_resolve = model_type._resolve_existing_checkin_request
                    original_create = model_type.create

                    def observe_resolve(model_self, *args, **kwargs):
                        result = original_resolve(model_self, *args, **kwargs)
                        if not result:
                            empty_lookup_observed.set()
                        return result

                    def observe_create(model_self, *args, **kwargs):
                        duplicate_create_started.set()
                        return original_create(model_self, *args, **kwargs)

                    with patch.object(
                        model_type,
                        "_resolve_existing_checkin_request",
                        autospec=True,
                        side_effect=observe_resolve,
                    ), patch.object(
                        model_type,
                        "create",
                        autospec=True,
                        side_effect=observe_create,
                    ):
                        outcome["result"] = model.with_context(
                            am_fitness_kiosk_company_id=branch.id,
                            am_fitness_kiosk_company_registry=(
                                branch.company_registry
                            ),
                        ).submit_kiosk_scan(
                            member, branch, request_id=request_id
                        )
                    cursor.execute("SELECT 1")
                    outcome["cursor_usable"] = cursor.fetchone()[0]
                    cursor.commit()
            except BaseException as error:
                errors.append(error)
                outcome["contender_traceback"] = traceback.format_exc()
            finally:
                contender_done.set()

        winner_thread = Thread(target=create_winner)
        contender_thread = Thread(target=submit_contender)
        try:
            winner_thread.start()
            contender_thread.start()
            self.assertTrue(winner_created.wait(5))
            self.assertTrue(
                empty_lookup_observed.wait(5),
                "contender did not observe an empty UUID lookup",
            )
            self.assertTrue(
                duplicate_create_started.wait(5),
                "contender did not enter the duplicate create",
            )
            self.assertFalse(
                contender_done.wait(0.25),
                "contender did not wait on the uncommitted unique UUID",
            )

            release_winner.set()
            winner_thread.join(5)
            contender_thread.join(5)

            self.assertFalse(winner_thread.is_alive())
            self.assertFalse(contender_thread.is_alive())
            self.assertFalse(errors, outcome)
            self.assertEqual(outcome["cursor_usable"], 1)
            self.assertEqual(
                outcome["result"],
                {
                    "checkin_id": outcome["winner_uuid"],
                    "status": "success",
                    "message": "Check-in successful.",
                },
            )
            with self.registry.cursor() as verify_cursor:
                verify_cursor.execute(
                    """
                    SELECT COUNT(*)
                      FROM member_checkin
                     WHERE request_id = %s OR rescan_request_id = %s
                    """,
                    [request_id, request_id],
                )
                self.assertEqual(verify_cursor.fetchone()[0], 1)
        finally:
            release_winner.set()
            winner_thread.join(5)
            contender_thread.join(5)
            with self.registry.cursor() as cleanup_cursor:
                cleanup_cursor.execute(
                    "DELETE FROM member_checkin WHERE request_id = %s",
                    [request_id],
                )
                cleanup_cursor.execute(
                    "DELETE FROM res_partner WHERE id = %s", [member_id]
                )
                cleanup_cursor.execute(
                    "DELETE FROM res_company WHERE id = %s", [branch_id]
                )
                cleanup_cursor.execute(
                    "DELETE FROM res_partner WHERE id = %s",
                    [branch_partner_id],
                )
                cleanup_cursor.commit()


@tagged("post_install", "-at_install")
class TestKioskScannerRequestIdStatic(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.script = (
            Path(__file__).parents[1] / "static/src/js/fitness_main_menu.js"
        ).read_text(encoding="utf-8")

    def test_hardware_scan_generates_one_request_id_before_any_rpc(self):
        attempt_body = self.script.split("_createScanAttempt: function(payload) {", 1)[1]
        attempt_body = attempt_body.split("_isRetryableTransportError: function", 1)[0]
        scan_body = self.script.split("_processHardwareScan: function(payload) {", 1)[1]
        scan_body = scan_body.split("_showVerifyingOverlay: function()", 1)[0]

        self.assertEqual(attempt_body.count("this._generateRequestId()"), 1)
        self.assertEqual(scan_body.count("this._createScanAttempt(payload)"), 1)
        self.assertLess(
            scan_body.index("this._createScanAttempt(payload)"), scan_body.index("this._rpc({")
        )

    def test_public_checkin_rpc_sends_the_scan_request_uuid(self):
        self.assertIn(
            "args: [memberNumber, latitude, longitude, attempt.requestId]",
            self.script,
        )

    def test_request_id_helper_prefers_random_uuid_and_has_v4_fallback(self):
        helper = self.script.split("_generateRequestId: function() {", 1)[1]
        helper = helper.split("_processHardwareScan: function(payload)", 1)[0]

        self.assertIn("cryptoApi.randomUUID()", helper)
        self.assertIn("cryptoApi.getRandomValues(bytes)", helper)
        self.assertIn("bytes[6] = (bytes[6] & 0x0f) | 0x40", helper)
        self.assertIn("bytes[8] = (bytes[8] & 0x3f) | 0x80", helper)

    def test_missing_crypto_is_a_controlled_scan_error(self):
        self.assertIn("if (!attempt)", self.script)
        self.assertIn("Secure request identification is unavailable.", self.script)
        missing_crypto = self.script.split("if (!attempt)", 1)[1].split("}", 1)[0]
        self.assertIn("this._resetScannerBuffer()", missing_crypto)
        self.assertNotIn("this._rpc({", missing_crypto)
