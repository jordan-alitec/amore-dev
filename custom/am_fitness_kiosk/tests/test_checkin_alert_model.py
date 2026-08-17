from datetime import timedelta
from threading import Event, Thread
import traceback
import uuid

from psycopg2.errors import SerializationFailure

from odoo import SUPERUSER_ID, api, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import new_test_user, tagged

from .test_checkin_baseline import TestCheckinBaseline


@tagged("post_install", "-at_install")
class TestCheckinAlertModel(TestCheckinBaseline):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.checkin = cls.env["member.checkin"].create(
            {
                "partner_id": cls.member.id,
                "company_id": cls.branch.id,
                "checkin_time": fields.Datetime.now(),
                "first_scan_at": fields.Datetime.now(),
                "business_date": fields.Date.today(),
            }
        )

    def _result(self, **overrides):
        result = {
            "code": "O1",
            "severity": "orange",
            "blocking": False,
            "staff_message": "Member has unpaid invoices.",
            "source_model": "account.move",
            "source_res_id": 41,
            "safe_details": {"invoice_count": 1, "has_overdue": False},
            "occurrence_key": "checkin:%s:O1:account.move:41" % self.checkin.id,
            "condition_key": "member:%s:O1:unpaid" % self.member.id,
            "evaluated_at": fields.Datetime.now(),
        }
        result.update(overrides)
        return result

    def test_same_occurrence_upserts_safe_details_without_duplicate(self):
        alert_model = self.env["member.checkin.alert"].sudo()
        first = alert_model._upsert_result(self.checkin, self._result())
        acknowledged_at = fields.Datetime.now()
        first.write(
            {
                "acknowledged_by_id": self.env.user.id,
                "acknowledged_at": acknowledged_at,
            }
        )
        second = alert_model._upsert_result(
            self.checkin,
            self._result(
                staff_message="Member has multiple unpaid invoices.",
                safe_details={"invoice_count": 3, "has_overdue": True},
            ),
        )

        alerts = alert_model.search(
            [("occurrence_key", "=", self._result()["occurrence_key"])]
        )
        self.assertEqual(alerts, first)
        self.assertEqual(second, first)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts.safe_details["invoice_count"], 3)
        self.assertTrue(alerts.safe_details["has_overdue"])
        self.assertEqual(
            alerts.staff_message, "Member has multiple unpaid invoices."
        )
        self.assertEqual(alerts.acknowledged_by_id, self.env.user)
        self.assertEqual(alerts.acknowledged_at, acknowledged_at)

    def test_occurrence_identity_cannot_claim_another_rule_or_source(self):
        alert_model = self.env["member.checkin.alert"].sudo()

        with self.assertRaises(ValidationError):
            alert_model._upsert_result(
                self.checkin,
                self._result(
                    occurrence_key="checkin:%s:O2:account.move:41"
                    % self.checkin.id
                ),
            )
        with self.assertRaises(ValidationError):
            alert_model._upsert_result(
                self.checkin,
                self._result(
                    occurrence_key="checkin:%s:O1:account.move:99"
                    % self.checkin.id
                ),
            )

    def test_two_cursor_upsert_race_retries_to_one_updated_occurrence(self):
        fixture_uuid = uuid.uuid4().hex
        occurrence_key = None
        with self.registry.cursor() as setup_cursor:
            setup_cursor.execute(
                """
                SELECT company.id, company.partner_id
                  FROM res_company company
                 ORDER BY company.id
                 LIMIT 1
                """
            )
            company_id, partner_id = setup_cursor.fetchone()
            setup_cursor.execute(
                """
                INSERT INTO member_checkin (
                    partner_id, company_id, checkin_uuid, checkin_time,
                    state, version, allow_gym_state,
                    create_uid, create_date, write_uid, write_date
                ) VALUES (
                    %s, %s, %s, NOW(), 'pending', 1, 'none',
                    1, NOW(), 1, NOW()
                ) RETURNING id
                """,
                [partner_id, company_id, fixture_uuid],
            )
            checkin_id = setup_cursor.fetchone()[0]
            setup_cursor.commit()
        occurrence_key = "checkin:%s:O1:invoices" % checkin_id

        winner_created = Event()
        release_winner = Event()
        contender_started = Event()
        contender_done = Event()
        outcome = {}
        errors = []

        def alert_result(count):
            return {
                "code": "O1",
                "severity": "orange",
                "blocking": False,
                "staff_message": "Member has unpaid invoices.",
                "safe_details": {
                    "invoice_count": count,
                    "has_overdue": count > 1,
                },
                "occurrence_key": occurrence_key,
                "condition_key": "member:%s:O1:unpaid" % partner_id,
                "evaluated_at": fields.Datetime.now(),
            }

        def create_winner():
            try:
                with self.registry.cursor() as cursor:
                    env = api.Environment(cursor, SUPERUSER_ID, {})
                    checkin = env["member.checkin"].browse(checkin_id)
                    checkin._run_orange_alert_phase(
                        "pre_effect", evaluators=(lambda _checkin: alert_result(1),)
                    )
                    winner_created.set()
                    release_winner.wait(5)
                    cursor.commit()
            except BaseException as error:
                errors.append(error)
                outcome["winner_traceback"] = traceback.format_exc()
                winner_created.set()
                release_winner.set()

        def contend_then_retry():
            winner_created.wait(5)
            try:
                with self.registry.cursor() as cursor:
                    env = api.Environment(cursor, SUPERUSER_ID, {})
                    checkin = env["member.checkin"].browse(checkin_id)
                    contender_started.set()
                    try:
                        checkin._run_orange_alert_phase(
                            "pre_effect",
                            evaluators=(lambda _checkin: alert_result(3),),
                        )
                    except SerializationFailure as error:
                        outcome["serialization_retry"] = True
                        outcome["serialization_pgcode"] = error.pgcode
                    cursor.execute("SELECT 1")
                    outcome["cursor_usable"] = cursor.fetchone()[0]
                    cursor.rollback()

                with self.registry.cursor() as retry_cursor:
                    retry_env = api.Environment(retry_cursor, SUPERUSER_ID, {})
                    retry_env["member.checkin"].browse(
                        checkin_id
                    )._run_orange_alert_phase(
                        "pre_effect",
                        evaluators=(lambda _checkin: alert_result(3),),
                    )
                    retry_cursor.commit()
            except BaseException as error:
                errors.append(error)
                outcome["contender_traceback"] = traceback.format_exc()
            finally:
                contender_done.set()

        winner_thread = Thread(target=create_winner)
        contender_thread = Thread(target=contend_then_retry)
        try:
            winner_thread.start()
            contender_thread.start()
            self.assertTrue(winner_created.wait(5))
            self.assertTrue(contender_started.wait(5))
            self.assertFalse(
                contender_done.wait(0.25),
                "contender did not wait for the occurrence transaction lock",
            )
            release_winner.set()
            winner_thread.join(5)
            contender_thread.join(5)

            self.assertFalse(winner_thread.is_alive())
            self.assertFalse(contender_thread.is_alive())
            self.assertFalse(errors, outcome)
            self.assertTrue(outcome.get("serialization_retry"), outcome)
            self.assertEqual(outcome.get("serialization_pgcode"), "40001")
            self.assertEqual(outcome.get("cursor_usable"), 1)
            with self.registry.cursor() as verify_cursor:
                verify_cursor.execute(
                    """
                    SELECT COUNT(*), MAX((safe_details->>'invoice_count')::int)
                      FROM member_checkin_alert
                     WHERE occurrence_key = %s
                    """,
                    [occurrence_key],
                )
                self.assertEqual(verify_cursor.fetchone(), (1, 3))
        finally:
            release_winner.set()
            winner_thread.join(5)
            contender_thread.join(5)
            with self.registry.cursor() as cleanup_cursor:
                cleanup_cursor.execute(
                    "DELETE FROM member_checkin_alert WHERE checkin_id = %s",
                    [checkin_id],
                )
                cleanup_cursor.execute(
                    "DELETE FROM member_checkin WHERE id = %s", [checkin_id]
                )
                cleanup_cursor.commit()

    def test_safe_details_reject_nested_and_case_variant_secrets(self):
        forbidden_details = (
            {"package_name": "Safe", "nested": {"QR Token": "secret"}},
            {"Birth-Date": "1990-01-01"},
            {"voucher": {"RedemptionCode": "redeem-me"}},
            {"invoice": {"NARRATION": "private note"}},
            {"payment_reference": "BANK-123"},
            {"Account Data": {"number": "123"}},
            {"session": {"cookie": "private"}},
            {"payload": {"member_name": "Private Person"}},
        )
        alert_model = self.env["member.checkin.alert"].sudo()

        for index, details in enumerate(forbidden_details):
            with self.subTest(details=details), self.assertRaises(ValidationError):
                alert_model._upsert_result(
                    self.checkin,
                    self._result(
                        occurrence_key="checkin:%s:O1:unsafe:%s"
                        % (self.checkin.id, index),
                        safe_details=details,
                    ),
                )

    def test_staff_message_rejects_source_derived_or_unknown_text(self):
        alert_model = self.env["member.checkin.alert"].sudo()

        for message in (
            "Member INV/2026/0042 has unpaid invoices.",
            "Voucher SECRET-123 is waiting.",
            "Private Person has unpaid invoices.",
            "An unreviewed operational summary.",
        ):
            with self.subTest(message=message), self.assertRaises(ValidationError):
                alert_model._upsert_result(
                    self.checkin,
                    self._result(staff_message=message),
                )

    def test_kiosk_alert_model_has_no_staff_monitor_projection(self):
        self.assertFalse(hasattr(self.env["member.checkin.alert"], "_safe_projection"))

    def test_alerts_cannot_be_unlinked_even_by_superuser(self):
        alert = self.env["member.checkin.alert"].sudo()._upsert_result(
            self.checkin, self._result()
        )

        with self.assertRaises(AccessError):
            alert.unlink()
        self.assertTrue(alert.exists())

    def test_internal_user_has_no_direct_alert_model_access(self):
        user = new_test_user(
            self.env,
            login="task10-alert-reader",
            groups="base.group_user",
            company_id=self.branch.id,
            company_ids=[(6, 0, self.branch.ids)],
        )
        alert_model = self.env["member.checkin.alert"].with_user(user)

        self.assertFalse(alert_model.check_access_rights("read", raise_exception=False))
        with self.assertRaises(AccessError):
            alert_model.search([])
        self.assertFalse(
            alert_model.check_access_rights("create", raise_exception=False)
        )
        self.assertFalse(
            alert_model.check_access_rights("write", raise_exception=False)
        )
        self.assertFalse(
            alert_model.check_access_rights("unlink", raise_exception=False)
        )

    def test_parent_and_alert_cannot_be_unlinked_even_by_superuser(self):
        alert = self.env["member.checkin.alert"].sudo()._upsert_result(
            self.checkin, self._result()
        )

        self.assertEqual(self.checkin.alert_ids, alert)
        self.assertEqual(alert.checkin_id, self.checkin)
        self.assertEqual(alert._fields["checkin_id"].ondelete, "cascade")
        with self.assertRaises(AccessError):
            self.checkin.sudo().unlink()
        self.assertTrue(self.checkin.exists())
        self.assertTrue(alert.exists())

    def test_orange_evaluator_failure_does_not_block_other_evaluators(self):
        original_get = type(self.checkin)._get_orange_alert_evaluators

        def broken(_checkin):
            raise RuntimeError("simulated Orange evaluator failure")

        def valid(checkin):
            return self._result(
                occurrence_key="checkin:%s:O2:birthday" % checkin.id,
                condition_key="member:%s:O2:birthday" % self.member.id,
                code="O2",
                staff_message="Member birthday today.",
                source_model=False,
                source_res_id=False,
                safe_details={"birthday_today": True},
            )

        def get_evaluators(record, phase):
            if phase == "pre_effect":
                return (broken, valid)
            return original_get(record, phase)

        from unittest.mock import patch

        with patch.object(
            type(self.checkin), "_get_orange_alert_evaluators", get_evaluators
        ):
            result = self.env["member.checkin"].submit_kiosk_scan(
                self.member,
                self.branch,
                request_id="1fdd83f0-7249-4fb7-94b2-4473934a622b",
                scan_at=fields.Datetime.now(),
            )

        checkin = self.env["member.checkin"].search(
            [("request_id", "=", "1fdd83f0-7249-4fb7-94b2-4473934a622b")]
        ).ensure_one()
        self.assertEqual(result["status"], "success")
        self.assertEqual(checkin.state, "success")
        self.assertEqual(len(checkin.alert_ids), 1)
        self.assertEqual(checkin.alert_ids.code, "O2")
        self.assertTrue(checkin.gym_entry_log_id)

    def test_post_effect_evaluator_runs_after_successful_domain_usage(self):
        original_get = type(self.checkin)._get_orange_alert_evaluators
        observed = {}

        def evaluate_after_usage(checkin):
            observed["gym_usage_count"] = self.env["gym.usage"].search_count(
                [("partner_id", "=", self.member.id)]
            )
            return {
                "code": "O3",
                "severity": "orange",
                "blocking": False,
                "staff_message": "Package usage reached its threshold.",
                "source_model": "service.package",
                "source_res_id": self.gym_package.id,
                "safe_details": {
                    "package_name": self.gym_package.product_id.name,
                    "threshold_type": "quantity",
                    "usage_percent": 33.33,
                    "remaining_units": self.gym_package.qty,
                },
                "occurrence_key": "checkin:%s:O3:service.package:%s"
                % (checkin.id, self.gym_package.id),
                "condition_key": "member:%s:O3:package:%s:usage-75"
                % (self.member.id, self.gym_package.id),
                "evaluated_at": fields.Datetime.now(),
            }

        def get_evaluators(record, phase):
            if phase == "post_effect":
                return (evaluate_after_usage,)
            return original_get(record, phase)

        from unittest.mock import patch

        with patch.object(
            type(self.checkin), "_get_orange_alert_evaluators", get_evaluators
        ):
            result = self.env["member.checkin"].submit_kiosk_scan(
                self.member,
                self.branch,
                request_id="79ddb33c-4b2c-44f0-91f3-d57a2c98490c",
                scan_at=fields.Datetime.now(),
            )

        checkin = self.env["member.checkin"].search(
            [("request_id", "=", "79ddb33c-4b2c-44f0-91f3-d57a2c98490c")]
        ).ensure_one()
        self.assertEqual(result["status"], "success")
        self.assertEqual(observed["gym_usage_count"], 1)
        self.assertEqual(checkin.alert_ids.code, "O3")

    def test_pre_effect_alert_persists_when_r1_blocks_scan(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "am_fitness.max_active_bookings", "10"
        )
        scan_at = fields.Datetime.now()
        business_date = self.env["member.checkin"]._get_branch_business_date(
            self.branch, scan_at
        )
        self.member.birthdate = business_date.replace(year=1992)
        fitness_class = self.env["fitness.class"].create(
            {
                "name": "Alert R1 Retention Class",
                "code": "ALERT-R1-RETENTION",
                "company_id": self.branch.id,
            }
        )
        studio = self.env["branch.studio"].create(
            {"name": "Alert R1 Studio", "company_id": self.branch.id, "spot_max": 4}
        )
        schedule = self.env["class.schedule"].create(
            {
                "class_id": fitness_class.id,
                "studio_id": studio.id,
                "company_id": self.branch.id,
                "start_datetime": scan_at - timedelta(minutes=20),
                "end_datetime": scan_at + timedelta(minutes=40),
                "state": "completed",
                "class_period_type": "normal",
            }
        )
        booking = self.env["class.booking"].create(
            {
                "partner_id": self.member.id,
                "class_schedule_id": schedule.id,
                "company_id": self.branch.id,
                "state": "booked",
            }
        )

        result = self.env["member.checkin"].submit_kiosk_scan(
            self.member,
            self.branch,
            request_id="a3ea9cb5-83ec-43b3-9f0c-a65048304090",
            scan_at=scan_at,
        )

        checkin = self.env["member.checkin"].search(
            [("request_id", "=", "a3ea9cb5-83ec-43b3-9f0c-a65048304090")]
        ).ensure_one()
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(checkin.state, "blocked")
        self.assertEqual(set(checkin.alert_ids.mapped("code")), {"O2", "R1"})
        self.assertEqual(
            checkin.alert_ids.filtered(lambda alert: alert.code == "R1").severity,
            "red",
        )
        self.assertEqual(booking.state, "booked")
