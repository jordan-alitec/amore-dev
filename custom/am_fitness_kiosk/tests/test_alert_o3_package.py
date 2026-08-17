from datetime import timedelta

from odoo import fields
from odoo.tests.common import tagged

from .test_allow_gym_grant import TestAllowGymGrant
from .test_checkin_baseline import TestCheckinBaseline


@tagged("post_install", "-at_install")
class TestAlertO3Package(TestCheckinBaseline):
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

    def _package(
        self,
        *,
        purchased_qty=100,
        remaining_qty=100,
        start_offset=-10,
        expiry_offset=10,
        state="valid",
        division="wellness",
        unlimited=False,
        additional_days=0,
        name=None,
    ):
        product = self.env["product.product"].create(
            {
                "name": name or "Task 12 O3 Package",
                "detailed_type": "service",
                "am_type": "service",
                "division": division,
                "package_qty": purchased_qty,
                "qty_unit": "entry",
                "unlimited": unlimited,
            }
        )
        vals = {
            "partner_id": self.member.id,
            "product_id": product.id,
            "state": state,
            "purchased_qty": purchased_qty,
            "qty": remaining_qty,
            "usage_branch_ids": [(6, 0, self.branch.ids)],
        }
        if start_offset is not None:
            vals["start_date"] = self.business_date + timedelta(days=start_offset)
        if expiry_offset is not None:
            vals["expiry_date"] = self.business_date + timedelta(days=expiry_offset)
        if additional_days:
            vals["additional_days"] = additional_days
        return self.env["service.package"].create(vals)

    def _results_by_source(self):
        return {
            result["source_res_id"]: result
            for result in self.checkin._evaluate_o3_package_thresholds()
        }

    def test_quantity_uses_exact_integer_boundary_and_preserves_multiple_records(self):
        below = self._package(purchased_qty=10000, remaining_qty=2501)
        exact = self._package(purchased_qty=10000, remaining_qty=2500)
        above = self._package(purchased_qty=10000, remaining_qty=2499)

        results = self._results_by_source()

        self.assertNotIn(below.id, results)
        self.assertEqual(set(results), {exact.id, above.id})
        self.assertEqual(results[exact.id]["safe_details"]["usage_percent"], 75.0)
        self.assertEqual(results[above.id]["safe_details"]["usage_percent"], 75.01)
        self.assertEqual(results[exact.id]["safe_details"]["threshold_type"], "quantity")

    def test_quantity_uses_checkin_company_warning_threshold(self):
        self.branch.kiosk_package_warning_percent = 80
        below = self._package(purchased_qty=100, remaining_qty=21)
        exact = self._package(purchased_qty=100, remaining_qty=20)

        results = self._results_by_source()

        self.assertNotIn(below.id, results)
        self.assertIn(exact.id, results)

    def test_foreign_branch_package_is_not_disclosed(self):
        other_branch = self.env["res.company"].create(
            {"name": "O3 Foreign Branch"}
        )
        foreign_package = self._package(remaining_qty=0)
        foreign_package.usage_branch_ids = [(6, 0, other_branch.ids)]

        self.assertNotIn(foreign_package.id, self._results_by_source())

    def test_duration_uses_persisted_business_date_at_exact_boundary(self):
        below = self._package(
            purchased_qty=10,
            remaining_qty=10,
            start_offset=-74,
            expiry_offset=26,
        )
        exact = self._package(
            purchased_qty=10,
            remaining_qty=10,
            start_offset=-75,
            expiry_offset=25,
        )
        above = self._package(
            purchased_qty=10,
            remaining_qty=10,
            start_offset=-76,
            expiry_offset=24,
        )

        results = self._results_by_source()

        self.assertNotIn(below.id, results)
        self.assertEqual(set(results), {exact.id, above.id})
        self.assertEqual(results[exact.id]["safe_details"]["duration_percent"], 75.0)
        self.assertEqual(results[exact.id]["safe_details"]["remaining_days"], 25)
        self.assertEqual(results[exact.id]["safe_details"]["threshold_type"], "duration")

    def test_duration_uses_checkin_company_warning_threshold(self):
        self.branch.kiosk_package_warning_percent = 80
        below = self._package(
            purchased_qty=10,
            remaining_qty=10,
            start_offset=-79,
            expiry_offset=21,
        )
        exact = self._package(
            purchased_qty=10,
            remaining_qty=10,
            start_offset=-80,
            expiry_offset=20,
        )

        results = self._results_by_source()

        self.assertNotIn(below.id, results)
        self.assertIn(exact.id, results)

    def test_combined_unlimited_and_missing_duration_components(self):
        combined = self._package(
            purchased_qty=100,
            remaining_qty=20,
            start_offset=-80,
            expiry_offset=20,
        )
        unlimited = self._package(
            purchased_qty=9999,
            remaining_qty=0,
            start_offset=-80,
            expiry_offset=20,
            unlimited=True,
        )
        quantity_only = self._package(
            purchased_qty=100,
            remaining_qty=20,
            start_offset=None,
            expiry_offset=None,
        )
        neither = self._package(
            purchased_qty=9999,
            remaining_qty=0,
            start_offset=None,
            expiry_offset=None,
            unlimited=True,
        )

        results = self._results_by_source()

        self.assertEqual(
            results[combined.id]["safe_details"]["threshold_type"],
            "quantity_and_duration",
        )
        self.assertEqual(
            results[unlimited.id]["safe_details"]["threshold_type"], "duration"
        )
        self.assertNotIn("usage_percent", results[unlimited.id]["safe_details"])
        self.assertEqual(
            results[quantity_only.id]["safe_details"]["threshold_type"],
            "quantity",
        )
        self.assertNotIn("duration_percent", results[quantity_only.id]["safe_details"])
        self.assertNotIn(neither.id, results)

    def test_inactive_invalid_and_suspended_fitness_packages_are_suppressed(self):
        for state in ("new", "done", "cancelled", "expired"):
            self._package(remaining_qty=0, state=state)
        future = self._package(remaining_qty=0, start_offset=1, expiry_offset=10)
        date_expired = self._package(remaining_qty=0, start_offset=-20, expiry_offset=-1)
        reversed_dates = self._package(
            purchased_qty=10,
            remaining_qty=10,
            start_offset=-1,
            expiry_offset=-5,
        )
        suspended_fitness = self._package(
            remaining_qty=0,
            division="fitness",
        )
        unaffected_wellness = self._package(remaining_qty=0, division="wellness")
        self.env["partner.suspension.history"].create(
            {
                "partner_id": self.member.id,
                "from_date": self.business_date - timedelta(days=1),
                "to_date": self.business_date + timedelta(days=1),
                "state": "done",
            }
        )

        results = self._results_by_source()

        self.assertNotIn(future.id, results)
        self.assertNotIn(date_expired.id, results)
        self.assertNotIn(reversed_dates.id, results)
        self.assertNotIn(suspended_fitness.id, results)
        self.assertIn(unaffected_wellness.id, results)

    def test_extended_package_uses_model_owned_effective_expiry(self):
        package = self._package(
            purchased_qty=10,
            remaining_qty=10,
            start_offset=-90,
            expiry_offset=-10,
            additional_days=30,
            state="extended",
        )

        result = self._results_by_source()[package.id]

        self.assertEqual(result["safe_details"]["threshold_type"], "duration")
        self.assertEqual(result["safe_details"]["effective_expiry"], "2026-08-04")

    def test_evaluator_registration_keeps_o4_pre_only_and_o3_pre_and_post(self):
        pre_names = {
            evaluator.__name__
            for evaluator in self.checkin._get_orange_alert_evaluators("pre_effect")
        }
        post_names = {
            evaluator.__name__
            for evaluator in self.checkin._get_orange_alert_evaluators("post_effect")
        }

        self.assertIn("_evaluate_o3_package_thresholds", pre_names)
        self.assertIn("_evaluate_o4_locker_thresholds", pre_names)
        self.assertEqual(post_names, {"_evaluate_o3_package_thresholds"})
        self.assertFalse(any("monitor" in name for name in pre_names | post_names))

    def test_post_effect_done_inclusion_is_limited_to_current_effect_source(self):
        current = self._package(remaining_qty=0, state="done")
        historical = self._package(remaining_qty=0, state="done")

        results = self.checkin.with_context(
            am_fitness_kiosk_alert_phase="post_effect",
            am_fitness_kiosk_o3_effect_package_ids=current.ids,
        )._evaluate_o3_package_thresholds()

        self.assertEqual(
            {result["source_res_id"] for result in results},
            {current.id},
        )
        self.assertNotIn(historical.id, {result["source_res_id"] for result in results})


@tagged("post_install", "-at_install")
class TestAlertO3Orchestration(TestCheckinBaseline):
    def _orchestrator(self):
        return self.env["member.checkin"].with_context(
            am_fitness_kiosk_company_id=self.branch.id,
            am_fitness_kiosk_company_registry=self.branch.company_registry,
        )

    def _scan(self, request_id):
        return self._orchestrator().submit_kiosk_scan(
            self.member,
            self.branch,
            request_id=request_id,
            scan_at=fields.Datetime.now(),
        )

    def _late_booking(self, scan_at):
        self.env["ir.config_parameter"].sudo().set_param(
            "am_fitness.max_active_bookings", "10"
        )
        fitness_class = self.env["fitness.class"].create(
            {
                "name": "Task 12 O3 Late Class",
                "code": "T12-O3-R1",
                "company_id": self.branch.id,
            }
        )
        studio = self.env["branch.studio"].create(
            {
                "name": "Task 12 O3 Late Studio",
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
        return self.env["class.booking"].create(
            {
                "partner_id": self.member.id,
                "class_schedule_id": schedule.id,
                "company_id": self.branch.id,
                "state": "booked",
            }
        )

    def test_successful_effect_upserts_the_same_o3_occurrence_with_new_balance(self):
        self.gym_package.write({"purchased_qty": 8, "qty": 2})

        result = self._scan("0f4a4c78-4289-4302-90b1-07b1e72d6707")
        checkin = self.env["member.checkin"].search(
            [("checkin_uuid", "=", result["checkin_id"])], limit=1
        )
        alerts = checkin.alert_ids.filtered(lambda alert: alert.code == "O3")

        self.assertEqual(result["status"], "success")
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts.source_res_id, self.gym_package.id)
        self.assertEqual(alerts.safe_details["usage_percent"], 87.5)
        self.assertEqual(alerts.safe_details["remaining_units"], 1)

    def test_post_effect_creates_o3_when_current_usage_crosses_threshold(self):
        self.gym_package.write({"purchased_qty": 4, "qty": 2})

        result = self._scan("5b7b4106-d6fd-470d-bfb8-bc186045a742")
        checkin = self.env["member.checkin"].search(
            [("checkin_uuid", "=", result["checkin_id"])], limit=1
        )
        alerts = checkin.alert_ids.filtered(lambda alert: alert.code == "O3")

        self.assertEqual(result["status"], "success")
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts.safe_details["usage_percent"], 75.0)

    def test_final_usage_creates_o3_after_package_transitions_to_done(self):
        self.gym_package.write({"purchased_qty": 1, "qty": 1})

        result = self._scan("9b8886ab-3760-4a48-8302-e99606b45c38")
        self.gym_package.invalidate_recordset()
        checkin = self.env["member.checkin"].search(
            [("checkin_uuid", "=", result["checkin_id"])], limit=1
        )
        alerts = checkin.alert_ids.filtered(lambda alert: alert.code == "O3")

        self.assertEqual(result["status"], "success")
        self.assertEqual(self.gym_package.state, "done")
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts.source_res_id, self.gym_package.id)
        self.assertEqual(alerts.safe_details["usage_percent"], 100.0)
        self.assertEqual(alerts.safe_details["remaining_units"], 0)

    def test_final_usage_upserts_existing_o3_after_package_becomes_done(self):
        self.gym_package.write({"purchased_qty": 4, "qty": 1})

        result = self._scan("5189ed13-5d8c-4cd8-8e2f-acb9a6a5f927")
        self.gym_package.invalidate_recordset()
        checkin = self.env["member.checkin"].search(
            [("checkin_uuid", "=", result["checkin_id"])], limit=1
        )
        alerts = checkin.alert_ids.filtered(lambda alert: alert.code == "O3")

        self.assertEqual(self.gym_package.state, "done")
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts.safe_details["usage_percent"], 100.0)
        self.assertEqual(alerts.safe_details["remaining_units"], 0)

    def test_display_only_completed_class_does_not_admit_historical_done_package(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "am_fitness.max_active_bookings", "10"
        )
        historical_product = self.fitness_product.copy(
            {
                "name": "Task 12 Historical Completed Class Package",
                "package_qty": 1,
            }
        )
        historical_package = self.env["service.package"].create(
            {
                "partner_id": self.member.id,
                "product_id": historical_product.id,
                "state": "done",
                "purchased_qty": 1,
                "qty": 0,
                "start_date": fields.Date.today() - timedelta(days=30),
                "expiry_date": fields.Date.today() + timedelta(days=1),
                "class_period_type": "normal",
                "usage_branch_ids": [(6, 0, self.branch.ids)],
            }
        )
        fitness_class = self.env["fitness.class"].create(
            {
                "name": "Task 12 Historical Completed Class",
                "code": "T12-O3-HIST",
                "company_id": self.branch.id,
            }
        )
        studio = self.env["branch.studio"].create(
            {
                "name": "Task 12 Historical Completed Studio",
                "company_id": self.branch.id,
                "spot_max": 2,
            }
        )
        scan_at = fields.Datetime.now()
        schedule = self.env["class.schedule"].create(
            {
                "class_id": fitness_class.id,
                "studio_id": studio.id,
                "company_id": self.branch.id,
                "start_datetime": scan_at + timedelta(minutes=30),
                "end_datetime": scan_at + timedelta(minutes=90),
                "state": "completed",
                "class_period_type": "normal",
            }
        )
        booking = self.env["class.booking"].create(
            {
                "partner_id": self.member.id,
                "class_schedule_id": schedule.id,
                "company_id": self.branch.id,
                "state": "attended",
                "service_package_id": historical_package.id,
            }
        )

        result = self._orchestrator().submit_kiosk_scan(
            self.member,
            self.branch,
            request_id="af336bf9-f5ca-4627-93f0-ff91ce805c1d",
            scan_at=scan_at,
        )
        checkin = self.env["member.checkin"].search(
            [("checkin_uuid", "=", result["checkin_id"])], limit=1
        )

        self.assertEqual(result["status"], "success")
        self.assertIn(booking, checkin.class_booking_ids)
        self.assertFalse(
            checkin.alert_ids.filtered(
                lambda alert: alert.code == "O3"
                and alert.source_res_id == historical_package.id
            )
        )

    def test_pre_effect_o3_persists_when_r1_blocks_before_package_usage(self):
        self.gym_package.write({"purchased_qty": 8, "qty": 2})
        scan_at = fields.Datetime.now()
        self._late_booking(scan_at)

        result = self._orchestrator().submit_kiosk_scan(
            self.member,
            self.branch,
            request_id="0b218239-108f-4820-b58b-bd4a06f8f404",
            scan_at=scan_at,
        )
        checkin = self.env["member.checkin"].search(
            [("checkin_uuid", "=", result["checkin_id"])], limit=1
        )
        checkin.invalidate_recordset(["alert_ids"])

        self.assertEqual(result["status"], "blocked")
        self.assertEqual(self.gym_package.qty, 2)
        self.assertEqual(set(checkin.alert_ids.mapped("code")), {"O3", "R1"})
        self.assertEqual(
            checkin.alert_ids.filtered(lambda alert: alert.code == "O3").safe_details[
                "usage_percent"
            ],
            75.0,
        )


@tagged("post_install", "-at_install")
class TestAlertO3AllowGymRescan(TestAllowGymGrant):
    def test_allow_gym_final_usage_persists_o3_after_package_becomes_done(self):
        self.gym_package.write({"purchased_qty": 1, "qty": 1})
        checkin, _booking = self._create_r1()
        self._as_authorized_staff(checkin)._grant_allow_gym_locked(checkin.version)
        checkin.invalidate_recordset()

        result = self._orchestrator().submit_kiosk_scan(
            self.member,
            self.branch,
            request_id="57dd51ab-1542-4432-a1a3-5cc0f74b6d8d",
            scan_at=fields.Datetime.now(),
        )
        self.gym_package.invalidate_recordset()
        checkin.invalidate_recordset(["alert_ids"])
        alerts = checkin.alert_ids.filtered(lambda alert: alert.code == "O3")

        self.assertEqual(result["status"], "success")
        self.assertEqual(self.gym_package.state, "done")
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts.safe_details["usage_percent"], 100.0)
        self.assertEqual(alerts.safe_details["remaining_units"], 0)
