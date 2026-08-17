from datetime import timedelta

from psycopg2 import Error as DatabaseError

from odoo import fields
from odoo.tests.common import tagged
from odoo.tools import mute_logger

from .test_checkin_baseline import TestCheckinBaseline


@tagged("post_install", "-at_install")
class TestAlertO4Locker(TestCheckinBaseline):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.business_date = fields.Date.from_string("2026-07-15")
        cls.checkin = cls.env["member.checkin"].create(
            {
                "partner_id": cls.member.id,
                "company_id": cls.branch.id,
                "checkin_time": fields.Datetime.from_string(
                    "2026-07-14 16:30:00"
                ),
                "first_scan_at": fields.Datetime.from_string(
                    "2026-07-14 16:30:00"
                ),
                "business_date": cls.business_date,
            }
        )
        cls.config = cls.env["locker.branch.config"].create(
            {"company_id": cls.branch.id, "rows": 1, "columns": 1}
        )

    def _locker(
        self,
        *,
        start_offset=-90,
        expiry_offset=10,
        partner=True,
        blocked=False,
        name=None,
    ):
        vals = {
            "name": name or "Task 12 Locker",
            "partner_id": self.member.id if partner else False,
            "blocked": blocked,
            "branch_locker_config_id": self.config.id,
        }
        if start_offset is not None:
            vals["rental_start_date"] = self.business_date + timedelta(
                days=start_offset
            )
        if expiry_offset is not None:
            vals["expiry_date"] = self.business_date + timedelta(days=expiry_offset)
        return self.env["branch.locker"].create(vals)

    def _results_by_source(self):
        return {
            result["source_res_id"]: result
            for result in self.checkin._evaluate_o4_locker_thresholds()
        }

    def test_remaining_duration_uses_exact_integer_boundary_and_multiple_lockers(self):
        above = self._locker(start_offset=-899, expiry_offset=101)
        exact = self._locker(start_offset=-900, expiry_offset=100)
        below = self._locker(start_offset=-901, expiry_offset=99)

        results = self._results_by_source()

        self.assertNotIn(above.id, results)
        self.assertEqual(set(results), {exact.id, below.id})
        self.assertEqual(results[exact.id]["safe_details"]["remaining_percent"], 10.0)
        self.assertEqual(results[below.id]["safe_details"]["remaining_percent"], 9.9)

    def test_remaining_duration_uses_checkin_company_warning_threshold(self):
        self.branch.kiosk_locker_warning_percent = 20
        above = self._locker(start_offset=-79, expiry_offset=21)
        exact = self._locker(start_offset=-80, expiry_offset=20)

        results = self._results_by_source()

        self.assertNotIn(above.id, results)
        self.assertIn(exact.id, results)

    def test_locker_from_another_branch_is_not_disclosed(self):
        foreign_branch = self.env["res.company"].create(
            {"name": "Task 12 Foreign Locker Branch"}
        )
        foreign_config = self.env["locker.branch.config"].create(
            {"company_id": foreign_branch.id, "rows": 1, "columns": 1}
        )
        foreign_locker = self.env["branch.locker"].create(
            {
                "name": "Task 12 Foreign Locker",
                "partner_id": self.member.id,
                "rental_start_date": self.business_date - timedelta(days=90),
                "expiry_date": self.business_date + timedelta(days=10),
                "branch_locker_config_id": foreign_config.id,
            }
        )

        self.assertNotIn(foreign_locker.id, self._results_by_source())

    def test_invalid_expired_legacy_blocked_and_unassigned_lockers_are_suppressed(self):
        invalid = (
            self._locker(expiry_offset=0),
            self._locker(expiry_offset=-1),
            self._locker(start_offset=1, expiry_offset=10),
            self._locker(start_offset=0, expiry_offset=0),
            self._locker(start_offset=10, expiry_offset=1),
            self._locker(start_offset=None, expiry_offset=10),
            self._locker(start_offset=-90, expiry_offset=None),
            self._locker(blocked=True),
            self._locker(partner=False),
        )

        results = self._results_by_source()

        self.assertFalse(set(results).intersection(record.id for record in invalid))

    def test_safe_summary_contains_only_approved_locker_fields(self):
        locker = self._locker(name="L-PRIVATE-SAFE")

        result = self._results_by_source()[locker.id]

        self.assertEqual(result["code"], "O4")
        self.assertEqual(result["source_model"], "branch.locker")
        self.assertEqual(
            set(result["safe_details"]),
            {
                "locker_identifier",
                "effective_start",
                "effective_expiry",
                "remaining_days",
                "remaining_percent",
            },
        )
        self.assertNotIn("member", repr(result["safe_details"]).lower())
        self.assertNotIn("sale", repr(result["safe_details"]).lower())

    @mute_logger("odoo.addons.am_fitness_kiosk.models.checkin_alert_service")
    def test_o4_and_other_evaluators_are_failure_isolated(self):
        locker = self._locker()

        def broken_evaluator(_checkin):
            raise ValueError("isolated evaluator failure")

        alerts = self.checkin._run_orange_alert_phase(
            "pre_effect",
            evaluators=(broken_evaluator, type(self.checkin)._evaluate_o4_locker_thresholds),
        )

        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts.code, "O4")
        self.assertEqual(alerts.source_res_id, locker.id)

    @mute_logger(
        "odoo.addons.am_fitness_kiosk.models.checkin_alert_service",
        "odoo.sql_db",
    )
    def test_database_error_rolls_back_only_failing_evaluator(self):
        locker = self._locker()

        def database_error(checkin):
            checkin.env.cr.execute("SELECT 1 / 0")

        try:
            with self.env.cr.savepoint():
                alerts = self.checkin._run_orange_alert_phase(
                    "pre_effect",
                    evaluators=(
                        database_error,
                        type(self.checkin)._evaluate_o4_locker_thresholds,
                    ),
                )
                self.checkin._write_lifecycle_values(
                    {"remarks": "usable after evaluator error"}
                )
        except DatabaseError as error:
            self.fail("Evaluator database error aborted the transaction: %s" % error)

        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts.code, "O4")
        self.assertEqual(alerts.source_res_id, locker.id)
        self.assertEqual(self.checkin.remarks, "usable after evaluator error")


@tagged("post_install", "-at_install")
class TestAlertO4Orchestration(TestCheckinBaseline):
    def test_pre_effect_o4_persists_when_r1_blocks(self):
        business_date = fields.Date.today()
        config = self.env["locker.branch.config"].create(
            {"company_id": self.branch.id, "rows": 1, "columns": 1}
        )
        locker = self.env["branch.locker"].create(
            {
                "name": "Task 12 R1 Locker",
                "partner_id": self.member.id,
                "rental_start_date": business_date - timedelta(days=90),
                "expiry_date": business_date + timedelta(days=10),
                "branch_locker_config_id": config.id,
            }
        )
        self.env["ir.config_parameter"].sudo().set_param(
            "am_fitness.max_active_bookings", "10"
        )
        scan_at = fields.Datetime.now()
        fitness_class = self.env["fitness.class"].create(
            {
                "name": "Task 12 O4 Late Class",
                "code": "T12-O4-R1",
                "company_id": self.branch.id,
            }
        )
        studio = self.env["branch.studio"].create(
            {
                "name": "Task 12 O4 Late Studio",
                "company_id": self.branch.id,
                "spot_max": 4,
            }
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
        self.env["class.booking"].create(
            {
                "partner_id": self.member.id,
                "class_schedule_id": schedule.id,
                "company_id": self.branch.id,
                "state": "booked",
            }
        )

        result = self.env["member.checkin"].with_context(
            am_fitness_kiosk_company_id=self.branch.id,
            am_fitness_kiosk_company_registry=self.branch.company_registry,
        ).submit_kiosk_scan(
            self.member,
            self.branch,
            request_id="d91ab579-425a-4db1-9fa5-478466f1716c",
            scan_at=scan_at,
        )
        checkin = self.env["member.checkin"].search(
            [("checkin_uuid", "=", result["checkin_id"])], limit=1
        )
        checkin.invalidate_recordset(["alert_ids"])

        self.assertEqual(result["status"], "blocked")
        self.assertEqual(set(checkin.alert_ids.mapped("code")), {"O4", "R1"})
        self.assertEqual(
            checkin.alert_ids.filtered(lambda alert: alert.code == "O4").source_res_id,
            locker.id,
        )
