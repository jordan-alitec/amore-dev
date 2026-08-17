from datetime import timedelta
from threading import Event, Thread
import traceback
from unittest.mock import patch

from psycopg2.errors import SerializationFailure

from odoo import SUPERUSER_ID, api, fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAlertO5FirstPackage(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.branch = cls.env["res.company"].create(
            {"name": "O5 Branch", "company_registry": "O5B"}
        )
        cls.member = cls.env["res.partner"].create(
            {
                "name": "O5 Member",
                "membership": "O5-MEMBER",
                "customer_rank": 1,
                "branch_code": "O5B",
                "home_branch_code": "O5B",
                "tz": "UTC",
            }
        )
        cls.now = fields.Datetime.now().replace(
            hour=2, minute=0, second=0, microsecond=0
        )
        cls.checkin = cls._new_checkin(cls.now)

    @classmethod
    def _new_checkin(cls, when=None):
        when = when or cls.now
        return cls.env["member.checkin"].create(
            {
                "partner_id": cls.member.id,
                "company_id": cls.branch.id,
                "checkin_time": when,
                "first_scan_at": when,
                "business_date": when.date(),
            }
        )

    def _package(
        self,
        *,
        member=None,
        purchase_date=None,
        state="valid",
        qty=3,
        first_usage_state=None,
        division="fitness",
        tendered_amount=100,
        **extra,
    ):
        product = self.env["product.product"].create(
            {
                "name": extra.pop("product_name", "O5 Service"),
                "detailed_type": "service",
                "am_type": "service",
                "division": division,
                "package_qty": 3,
                "qty_unit": "entry",
                "is_trial": extra.pop("is_trial", False),
            }
        )
        vals = {
            "partner_id": (member or self.member).id,
            "product_id": product.id,
            "state": state,
            "purchase_date": purchase_date or fields.Date.from_string("2026-01-01"),
            "start_date": fields.Date.from_string("2026-01-01"),
            "expiry_date": fields.Date.from_string("2026-12-31"),
            "purchased_qty": 3,
            "qty": qty,
            "tendered_amount": tendered_amount,
            "usage_branch_ids": [(6, 0, self.branch.ids)],
        }
        if first_usage_state is not None:
            vals["first_usage_state"] = first_usage_state
        vals.update(extra)
        return self.env["service.package"].create(vals)

    def _usage(self, package, checkin=None, usage_type="gym"):
        context = {
            "am_fitness_kiosk_member_checkin_id": (checkin or self.checkin).id,
            "am_fitness_kiosk_first_usage_type": usage_type,
        }
        return self.env["package.usage"].with_context(**context).create(
            {
                "partner_id": package.partner_id.id,
                "package_type": "service",
                "service_package_id": package.id,
                "start_datetime": self.now,
                "deduction_date": self.now.date(),
                "qty": 1,
            }
        )

    def _o5_alerts(self, checkin=None):
        return self.env["member.checkin.alert"].sudo().search(
            [("checkin_id", "=", (checkin or self.checkin).id), ("code", "=", "O5")]
        )

    def test_new_package_confirm_persists_origin_and_first_o5(self):
        package = self._package()
        usage = self._usage(package)

        self.assertEqual(package.first_usage_state, "unused")
        self.assertEqual(usage.member_checkin_id, self.checkin)
        usage.button_confirm()

        self.assertEqual(package.first_usage_state, "used")
        self.assertEqual(package.first_used_at, self.now)
        self.assertEqual(package.first_usage_type, "gym")
        self.assertEqual(package.first_usage_checkin_id, self.checkin)
        alert = self._o5_alerts().ensure_one()
        self.assertEqual(alert.source_model, "service.package")
        self.assertEqual(alert.source_res_id, package.id)
        self.assertEqual(
            alert.safe_details,
            {
                "package_name": package.product_id.name,
                "first_use_type": "gym",
                "first_used_at": fields.Datetime.to_string(self.now),
            },
        )

    def test_unknown_history_records_provenance_without_o5(self):
        package = self._package(first_usage_state="unknown", division="wellness")
        usage = self._usage(package, usage_type="wellness")

        usage.button_confirm()

        self.assertEqual(package.first_usage_state, "used")
        self.assertEqual(package.first_usage_type, "wellness")
        self.assertEqual(package.first_usage_checkin_id, self.checkin)
        self.assertFalse(self._o5_alerts())

    def test_historical_import_defaults_unknown_while_normal_create_is_unused(self):
        normal = self._package()
        historical = self.env["service.package"].with_context(
            am_fitness_kiosk_historical_package=True
        ).create(
            {
                "partner_id": self.member.id,
                "product_id": normal.product_id.id,
                "state": "valid",
                "purchased_qty": 1,
                "qty": 1,
                "tendered_amount": 100,
            }
        )

        self.assertEqual(normal.first_usage_state, "unused")
        self.assertEqual(historical.first_usage_state, "unknown")

    def test_second_use_keeps_provenance_and_second_package_never_alerts(self):
        first = self._package(purchase_date=fields.Date.from_string("2026-01-01"))
        later = self._package(purchase_date=fields.Date.from_string("2026-02-01"))
        later_usage = self._usage(later, usage_type="pt")

        later_usage.button_confirm()

        self.assertEqual(later.first_usage_state, "used")
        self.assertFalse(self._o5_alerts())

        first_usage = self._usage(first, usage_type="class")
        first_usage.button_confirm()
        original = (
            first.first_used_at,
            first.first_usage_type,
            first.first_usage_checkin_id,
        )
        second_checkin = self._new_checkin(self.now + timedelta(hours=1))
        self._usage(first, second_checkin, usage_type="gym").button_confirm()

        self.assertEqual(
            (first.first_used_at, first.first_usage_type, first.first_usage_checkin_id),
            original,
        )
        self.assertEqual(len(self._o5_alerts()), 1)
        self.assertFalse(self._o5_alerts(second_checkin))

    def test_qualifying_helper_excludes_ineligible_and_shared_packages(self):
        other = self.env["res.partner"].create(
            {"name": "O5 Other", "customer_rank": 1}
        )
        valid = self._package(purchase_date=fields.Date.from_string("2026-06-01"))
        exclusions = [
            self._package(state="cancelled"),
            self._package(refunded=True),
            self._package(is_trial=True),
            self._package(is_referral_gift=True),
            self._package(tendered_amount=0),
        ]
        parent = self._package(tendered_amount=0)
        exclusions.append(self._package(parent_package_id=parent.id))
        shared = self._package(member=other)
        shared.shared_partner_ids = self.member

        self.assertEqual(
            self.env["service.package"]._get_first_qualifying_package(self.member),
            valid,
        )

    def test_failed_and_blocked_effects_do_not_mark_or_alert(self):
        package = self._package(qty=0)
        usage = self._usage(package)

        with self.assertRaises(UserError):
            usage.button_confirm()
        self.checkin._run_orange_alert_phase("pre_effect")

        self.assertEqual(usage.state, "draft")
        self.assertEqual(package.first_usage_state, "unused")
        self.assertFalse(package.first_used_at)
        self.assertFalse(self._o5_alerts())

    def test_r1_blocked_scan_never_reaches_usage_marker_or_o5(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "am_fitness.max_active_bookings", "10"
        )
        package = self._package()
        fitness_class = self.env["fitness.class"].create(
            {"name": "O5 Blocked Class", "code": "O5-BLOCK", "company_id": self.branch.id}
        )
        studio = self.env["branch.studio"].create(
            {"name": "O5 Blocked Studio", "company_id": self.branch.id, "spot_max": 4}
        )
        schedule = self.env["class.schedule"].create(
            {
                "class_id": fitness_class.id,
                "studio_id": studio.id,
                "company_id": self.branch.id,
                "start_datetime": self.now - timedelta(minutes=20),
                "end_datetime": self.now + timedelta(minutes=40),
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
                "service_package_id": package.id,
            }
        )
        orchestrator = self.env["member.checkin"].with_context(
            am_fitness_kiosk_company_id=self.branch.id,
            am_fitness_kiosk_company_registry=self.branch.company_registry,
        )

        result = orchestrator.submit_kiosk_scan(
            self.member,
            self.branch,
            request_id="f63ee85d-e311-44d6-bc7b-ea544720a513",
            scan_at=self.now,
        )
        blocked = self.env["member.checkin"].search(
            [("request_id", "=", "f63ee85d-e311-44d6-bc7b-ea544720a513")]
        ).ensure_one()

        self.assertEqual(result["status"], "blocked")
        self.assertEqual(blocked.r1_class_booking_id, booking)
        self.assertFalse(booking.package_usage_id)
        self.assertEqual(package.first_usage_state, "unused")
        self.assertFalse(package.first_used_at)
        self.assertFalse(
            self.env["member.checkin.alert"].sudo().search(
                [("checkin_id", "=", blocked.id), ("code", "=", "O5")]
            )
        )

    def test_marker_and_alert_roll_back_with_failed_effect_savepoint(self):
        package = self._package()
        usage = self._usage(package)

        with self.assertRaisesRegex(RuntimeError, "abort after marker"):
            with self.env.cr.savepoint():
                usage.button_confirm()
                raise RuntimeError("abort after marker")
        package.invalidate_recordset()
        usage.invalidate_recordset()

        self.assertEqual(package.first_usage_state, "unused")
        self.assertEqual(usage.state, "draft")
        self.assertFalse(self._o5_alerts())
        usage.button_confirm()
        self.assertEqual(package.first_usage_state, "used")
        self.assertEqual(len(self._o5_alerts()), 1)

    def test_context_partner_mismatch_is_not_persisted_or_alerted(self):
        other_member = self.env["res.partner"].create(
            {"name": "Wrong O5 Member", "customer_rank": 1}
        )
        wrong_checkin = self.env["member.checkin"].create(
            {
                "partner_id": other_member.id,
                "company_id": self.branch.id,
                "checkin_time": self.now,
                "business_date": self.now.date(),
            }
        )
        package = self._package()
        usage = self._usage(package, wrong_checkin)

        usage.button_confirm()

        self.assertFalse(usage.member_checkin_id)
        self.assertFalse(package.first_usage_checkin_id)
        self.assertEqual(package.first_usage_state, "used")
        self.assertFalse(self._o5_alerts(wrong_checkin))

    def test_reused_draft_prefers_current_trusted_checkin_origin(self):
        package = self._package()
        older_checkin = self.checkin
        current_checkin = self._new_checkin(self.now + timedelta(hours=1))
        usage = self._usage(package, older_checkin, usage_type="class")

        usage.with_context(
            am_fitness_kiosk_member_checkin_id=current_checkin.id,
            am_fitness_kiosk_first_usage_type="gym",
        ).button_confirm()

        self.assertEqual(usage.member_checkin_id, current_checkin)
        self.assertEqual(package.first_usage_checkin_id, current_checkin)
        self.assertEqual(package.first_usage_type, "gym")
        self.assertFalse(self._o5_alerts(older_checkin))
        self.assertEqual(len(self._o5_alerts(current_checkin)), 1)

        retry_won = package._mark_and_evaluate_first_use(
            self.now + timedelta(hours=1),
            "gym",
            member_checkin=current_checkin,
        )
        self.assertFalse(retry_won)
        self.assertEqual(len(self._o5_alerts(current_checkin)), 1)

    def test_reused_draft_rejects_mismatched_current_origin_without_fallback(self):
        package = self._package()
        usage = self._usage(package, self.checkin, usage_type="class")
        other_member = self.env["res.partner"].create(
            {"name": "O5 Wrong Current Member", "customer_rank": 1}
        )
        wrong_current = self.env["member.checkin"].create(
            {
                "partner_id": other_member.id,
                "company_id": self.branch.id,
                "checkin_time": self.now + timedelta(hours=1),
                "business_date": self.now.date(),
            }
        )

        usage.with_context(
            am_fitness_kiosk_member_checkin_id=wrong_current.id,
            am_fitness_kiosk_first_usage_type="gym",
        ).button_confirm()

        self.assertFalse(usage.member_checkin_id)
        self.assertFalse(package.first_usage_checkin_id)
        self.assertEqual(package.first_usage_state, "used")
        self.assertFalse(self._o5_alerts(self.checkin))
        self.assertFalse(self._o5_alerts(wrong_current))

    def test_ordinary_class_show_up_marks_attendance_without_package_usage(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "am_fitness.max_active_bookings", "10"
        )
        package = self._package()
        fitness_class = self.env["fitness.class"].create(
            {"name": "O5 Class", "code": "O5-CLASS", "company_id": self.branch.id}
        )
        studio = self.env["branch.studio"].create(
            {"name": "O5 Studio", "company_id": self.branch.id, "spot_max": 4}
        )
        schedule = self.env["class.schedule"].create(
            {
                "class_id": fitness_class.id,
                "studio_id": studio.id,
                "company_id": self.branch.id,
                "start_datetime": self.now + timedelta(minutes=30),
                "end_datetime": self.now + timedelta(minutes=90),
                "state": "registration",
                "class_period_type": "normal",
            }
        )
        booking = self.env["class.booking"].create(
            {
                "partner_id": self.member.id,
                "class_schedule_id": schedule.id,
                "company_id": self.branch.id,
                "state": "booked",
                "service_package_id": package.id,
            }
        )

        result = self.member.with_company(self.branch)._process_class_booking_checkin(
            booking, self.checkin, self.now
        )
        booking.invalidate_recordset()

        self.assertTrue(result)
        self.assertEqual(booking.state, "show_up")
        self.assertFalse(booking.package_usage_id)
        self.assertEqual(package.qty, 3)
        self.assertEqual(package.first_usage_state, "used")
        self.assertEqual(package.first_usage_type, "class")
        self.assertEqual(len(self._o5_alerts()), 1)

    def test_gym_path_propagates_durable_origin_to_nested_package_usage(self):
        package = self._package()

        entry_log = self.member.with_company(self.branch)._process_gym_usage_checkin(
            self.checkin, self.now, service_package=package
        )

        gym_usage = self.env["gym.usage"].search(
            [("partner_id", "=", self.member.id)], limit=1
        )
        self.assertTrue(entry_log)
        self.assertEqual(gym_usage.package_usage_id.member_checkin_id, self.checkin)
        self.assertEqual(package.first_usage_state, "used")
        self.assertEqual(package.first_usage_type, "gym")
        self.assertEqual(package.first_usage_checkin_id, self.checkin)
        self.assertEqual(len(self._o5_alerts()), 1)

    def test_delayed_class_confirmation_resolves_show_up_checkin_origin(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "am_fitness.max_active_bookings", "10"
        )
        package = self._package()
        fitness_class = self.env["fitness.class"].create(
            {"name": "O5 Delayed Class", "code": "O5-DELAY", "company_id": self.branch.id}
        )
        studio = self.env["branch.studio"].create(
            {"name": "O5 Delayed Studio", "company_id": self.branch.id, "spot_max": 4}
        )
        schedule = self.env["class.schedule"].create(
            {
                "class_id": fitness_class.id,
                "studio_id": studio.id,
                "company_id": self.branch.id,
                "start_datetime": self.now + timedelta(minutes=30),
                "end_datetime": self.now + timedelta(minutes=90),
                "state": "registration",
                "class_period_type": "normal",
            }
        )
        booking = self.env["class.booking"].create(
            {
                "partner_id": self.member.id,
                "class_schedule_id": schedule.id,
                "company_id": self.branch.id,
                "state": "booked",
                "service_package_id": package.id,
            }
        )
        self.member.with_company(self.branch)._process_class_booking_checkin(
            booking, self.checkin, self.now
        )
        self.checkin._transition(
            {"pending"},
            "success",
            expected_version=self.checkin.version,
            values={
                "checkin_type": "class",
                "result_code": "CLASS_CHECKIN_SUCCESS",
                "completed_at": self.now,
                "class_booking_ids": [(6, 0, booking.ids)],
            },
        )

        booking.with_context({}).set_attended()

        self.assertTrue(booking.package_usage_id)
        self.assertEqual(booking.package_usage_id.member_checkin_id, self.checkin)

    def test_non_kiosk_class_confirmation_infers_class_type_without_o5(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "am_fitness.max_active_bookings", "10"
        )
        package = self._package()
        fitness_class = self.env["fitness.class"].create(
            {"name": "O5 Staff Class", "code": "O5-STAFF", "company_id": self.branch.id}
        )
        studio = self.env["branch.studio"].create(
            {"name": "O5 Staff Studio", "company_id": self.branch.id, "spot_max": 4}
        )
        schedule = self.env["class.schedule"].create(
            {
                "class_id": fitness_class.id,
                "studio_id": studio.id,
                "company_id": self.branch.id,
                "start_datetime": self.now + timedelta(minutes=30),
                "end_datetime": self.now + timedelta(minutes=90),
                "state": "registration",
                "class_period_type": "normal",
            }
        )
        booking = self.env["class.booking"].create(
            {
                "partner_id": self.member.id,
                "class_schedule_id": schedule.id,
                "company_id": self.branch.id,
                "state": "show_up",
                "service_package_id": package.id,
            }
        )

        booking.set_attended()

        self.assertEqual(package.first_usage_state, "used")
        self.assertEqual(package.first_usage_type, "class")
        self.assertFalse(package.first_usage_checkin_id)
        self.assertFalse(self._o5_alerts())

    def test_explicit_pt_wellness_and_other_types_use_canonical_boundary(self):
        for sequence, usage_type in enumerate(("pt", "wellness", "other"), start=1):
            member = self.env["res.partner"].create(
                {"name": "O5 Type %s" % usage_type, "customer_rank": 1}
            )
            checkin = self.env["member.checkin"].create(
                {
                    "partner_id": member.id,
                    "company_id": self.branch.id,
                    "checkin_time": self.now + timedelta(hours=sequence),
                    "business_date": self.now.date(),
                }
            )
            package = self._package(member=member, division=usage_type if usage_type != "other" else "fitness")
            usage = self.env["package.usage"].with_context(
                am_fitness_kiosk_member_checkin_id=checkin.id,
                am_fitness_kiosk_first_usage_type=usage_type,
            ).create(
                {
                    "partner_id": member.id,
                    "package_type": "service",
                    "service_package_id": package.id,
                    "start_datetime": checkin.checkin_time,
                    "qty": 1,
                }
            )
            usage.button_confirm()
            self.assertEqual(package.first_usage_type, usage_type)
            self.assertEqual(
                self.env["member.checkin.alert"].sudo().search_count(
                    [("checkin_id", "=", checkin.id), ("code", "=", "O5")]
                ),
                1,
            )

    def test_required_fitness_pt_path_propagates_origin_to_both_usages(self):
        fitness = self._package(
            purchase_date=fields.Date.from_string("2026-01-01"),
            division="fitness",
            product_name="O5 PT Required Fitness",
        )
        pt_product = self.env["product.product"].create(
            {
                "name": "O5 PT Package",
                "detailed_type": "service",
                "am_type": "service",
                "division": "pt",
                "package_qty": 3,
                "qty_unit": "entry",
                "required_fitness_package": True,
            }
        )
        pt_package = self.env["service.package"].create(
            {
                "partner_id": self.member.id,
                "product_id": pt_product.id,
                "state": "valid",
                "purchase_date": fields.Date.from_string("2026-02-01"),
                "start_date": fields.Date.from_string("2026-01-01"),
                "expiry_date": fields.Date.from_string("2026-12-31"),
                "purchased_qty": 3,
                "qty": 3,
                "tendered_amount": 100,
            }
        )
        trainer = self.env["hr.employee"].create(
            {
                "name": "O5 PT Trainer",
                "company_id": self.branch.id,
                "trainer_booking": True,
            }
        )
        booking = self.env["trainer.booking"].with_company(self.branch).create(
            {
                "partner_id": self.member.id,
                "trainer_id": trainer.id,
                "datetime_start": self.now + timedelta(minutes=30),
                "datetime_end": self.now + timedelta(minutes=90),
                "company_id": self.branch.id,
                "state": "book",
            }
        )

        processed, pt_usage, _entry, fitness_usage = self.member.with_company(
            self.branch
        )._process_trainer_booking_checkin_with_gym(
            booking, self.checkin, self.now
        )

        self.assertTrue(processed)
        self.assertEqual(pt_usage.member_checkin_id, self.checkin)
        self.assertEqual(fitness_usage.member_checkin_id, self.checkin)
        self.assertEqual(pt_package.first_usage_type, "pt")
        self.assertEqual(fitness.first_usage_type, "pt")
        self.assertEqual(len(self._o5_alerts()), 1)

    def test_non_kiosk_wellness_usage_infers_type_without_o5(self):
        if "therapy_order_id" not in self.env["package.usage"]._fields:
            self.skipTest("am_wellness is not installed in this module stack")
        member = self.env["res.partner"].create(
            {"name": "O5 Wellness Member", "customer_rank": 1}
        )
        package = self._package(member=member, division="wellness")
        order = self.env["therapy.order"].create(
            {"partner_id": member.id, "date": self.now, "company_id": self.branch.id}
        )
        usage = self.env["package.usage"].create(
            {
                "partner_id": member.id,
                "package_type": "service",
                "service_package_id": package.id,
                "therapy_order_id": order.id,
                "start_datetime": self.now,
                "qty": 1,
            }
        )

        usage.button_confirm()

        self.assertEqual(package.first_usage_state, "used")
        self.assertEqual(package.first_usage_type, "wellness")
        self.assertFalse(package.first_usage_checkin_id)
        self.assertFalse(
            self.env["member.checkin.alert"].sudo().search(
                [("source_model", "=", "service.package"), ("source_res_id", "=", package.id)]
            )
        )


@tagged("post_install", "-at_install")
class TestAlertO5Concurrency(TransactionCase):
    def _create_committed_fixture(self):
        with self.registry.cursor() as cursor:
            env = api.Environment(cursor, SUPERUSER_ID, {})
            branch = env.company
            suffix = fields.Datetime.now().strftime("%H%M%S%f")
            member = env["res.partner"].create(
                {"name": "O5 Concurrent " + suffix, "customer_rank": 1}
            )
            product = env["product.product"].create(
                {
                    "name": "O5 Concurrent Service " + suffix,
                    "detailed_type": "service",
                    "am_type": "service",
                    "division": "fitness",
                    "package_qty": 2,
                    "qty_unit": "entry",
                }
            )
            package = env["service.package"].create(
                {
                    "partner_id": member.id,
                    "product_id": product.id,
                    "state": "valid",
                    "purchase_date": fields.Date.today(),
                    "purchased_qty": 2,
                    "qty": 2,
                    "tendered_amount": 100,
                }
            )
            checkins = env["member.checkin"].create(
                [
                    {
                        "partner_id": member.id,
                        "company_id": branch.id,
                        "checkin_time": fields.Datetime.now(),
                        "business_date": fields.Date.today(),
                    }
                    for _index in range(2)
                ]
            )
            usages = env["package.usage"].create(
                [
                    {
                        "partner_id": member.id,
                        "package_type": "service",
                        "service_package_id": package.id,
                        "member_checkin_id": checkin.id,
                        "start_datetime": fields.Datetime.now(),
                        "qty": 1,
                    }
                    for checkin in checkins
                ]
            )
            fixture = {
                "package_id": package.id,
                "checkin_ids": checkins.ids,
                "usage_ids": usages.ids,
            }
            cursor.commit()
            return fixture

    def test_two_confirmations_retry_40001_with_one_o5_winner(self):
        fixture = self._create_committed_fixture()
        winner_locked = Event()
        release_winner = Event()
        contender_started = Event()
        contender_finished = Event()
        outcomes = {}
        errors = []
        package_model = type(self.env["service.package"])
        original_mark = package_model._mark_first_use

        def coordinated_mark(package, *args, **kwargs):
            result = original_mark(package, *args, **kwargs)
            if package.env.context.get("test_o5_pause_winner"):
                winner_locked.set()
                release_winner.wait(5)
            return result

        def confirm_winner():
            try:
                with self.registry.cursor() as cursor:
                    env = api.Environment(cursor, SUPERUSER_ID, {})
                    env["package.usage"].browse(fixture["usage_ids"][0]).with_context(
                        test_o5_pause_winner=True,
                        am_fitness_kiosk_first_usage_type="gym",
                    ).button_confirm()
                    cursor.commit()
                    outcomes["winner"] = True
            except BaseException as error:
                errors.append(error)
                outcomes["winner_traceback"] = traceback.format_exc()
                winner_locked.set()
                release_winner.set()

        def confirm_contender():
            winner_locked.wait(5)
            contender_started.set()
            try:
                try:
                    with self.registry.cursor() as cursor:
                        env = api.Environment(cursor, SUPERUSER_ID, {})
                        env["package.usage"].browse(
                            fixture["usage_ids"][1]
                        ).with_context(
                            am_fitness_kiosk_first_usage_type="pt"
                        ).button_confirm()
                        cursor.commit()
                except SerializationFailure as error:
                    outcomes["serialization_pgcode"] = error.pgcode
                    with self.registry.cursor() as retry_cursor:
                        retry_env = api.Environment(retry_cursor, SUPERUSER_ID, {})
                        retry_env["package.usage"].browse(
                            fixture["usage_ids"][1]
                        ).with_context(
                            am_fitness_kiosk_first_usage_type="pt"
                        ).button_confirm()
                        retry_cursor.commit()
                    outcomes["retried"] = True
            except BaseException as error:
                errors.append(error)
                outcomes["contender_traceback"] = traceback.format_exc()
            finally:
                contender_finished.set()

        try:
            with patch.object(package_model, "_mark_first_use", coordinated_mark):
                winner = Thread(target=confirm_winner)
                contender = Thread(target=confirm_contender)
                winner.start()
                self.assertTrue(winner_locked.wait(5))
                contender.start()
                self.assertTrue(contender_started.wait(5))
                self.assertFalse(
                    contender_finished.wait(0.25),
                    "contender did not block on the service.package row lock",
                )
                release_winner.set()
                winner.join(5)
                contender.join(5)

            self.assertFalse(winner.is_alive())
            self.assertFalse(contender.is_alive())
            self.assertFalse(errors, outcomes)
            self.assertEqual(outcomes.get("serialization_pgcode"), "40001")
            self.assertTrue(outcomes.get("retried"))
            with self.registry.cursor() as cursor:
                env = api.Environment(cursor, SUPERUSER_ID, {})
                package = env["service.package"].browse(fixture["package_id"])
                self.assertEqual(package.first_usage_state, "used")
                self.assertEqual(
                    env["member.checkin.alert"].sudo().search_count(
                        [
                            ("checkin_id", "in", fixture["checkin_ids"]),
                            ("code", "=", "O5"),
                        ]
                    ),
                    1,
                )
                self.assertEqual(package.first_usage_checkin_id.id, fixture["checkin_ids"][0])
        finally:
            release_winner.set()

    def test_direct_marker_contention_retries_with_one_transition_and_o5(self):
        fixture = self._create_committed_fixture()
        winner_locked = Event()
        release_winner = Event()
        contender_started = Event()
        contender_finished = Event()
        outcomes = {}
        errors = []
        package_model = type(self.env["service.package"])
        original_mark = package_model._mark_first_use

        def coordinated_mark(package, *args, **kwargs):
            result = original_mark(package, *args, **kwargs)
            if package.env.context.get("test_o5_pause_direct_winner"):
                winner_locked.set()
                release_winner.wait(5)
            return result

        def mark_winner():
            try:
                with self.registry.cursor() as cursor:
                    env = api.Environment(cursor, SUPERUSER_ID, {})
                    package = env["service.package"].browse(fixture["package_id"])
                    checkin = env["member.checkin"].browse(
                        fixture["checkin_ids"][0]
                    )
                    outcomes["winner_won"] = package.with_context(
                        test_o5_pause_direct_winner=True
                    )._mark_and_evaluate_first_use(
                        fields.Datetime.now(), "gym", member_checkin=checkin
                    )
                    cursor.commit()
            except BaseException as error:
                errors.append(error)
                outcomes["winner_traceback"] = traceback.format_exc()
                winner_locked.set()
                release_winner.set()

        def mark_contender():
            winner_locked.wait(5)
            contender_started.set()
            try:
                try:
                    with self.registry.cursor() as cursor:
                        env = api.Environment(cursor, SUPERUSER_ID, {})
                        package = env["service.package"].browse(
                            fixture["package_id"]
                        )
                        checkin = env["member.checkin"].browse(
                            fixture["checkin_ids"][1]
                        )
                        outcomes["contender_initial"] = (
                            package._mark_and_evaluate_first_use(
                                fields.Datetime.now(),
                                "pt",
                                member_checkin=checkin,
                            )
                        )
                        cursor.commit()
                except SerializationFailure as error:
                    outcomes["serialization_pgcode"] = error.pgcode
                    with self.registry.cursor() as retry_cursor:
                        retry_env = api.Environment(
                            retry_cursor, SUPERUSER_ID, {}
                        )
                        package = retry_env["service.package"].browse(
                            fixture["package_id"]
                        )
                        checkin = retry_env["member.checkin"].browse(
                            fixture["checkin_ids"][1]
                        )
                        outcomes["contender_retry_won"] = (
                            package._mark_and_evaluate_first_use(
                                fields.Datetime.now(),
                                "pt",
                                member_checkin=checkin,
                            )
                        )
                        retry_cursor.commit()
            except BaseException as error:
                errors.append(error)
                outcomes["contender_traceback"] = traceback.format_exc()
            finally:
                contender_finished.set()

        try:
            with patch.object(package_model, "_mark_first_use", coordinated_mark):
                winner = Thread(target=mark_winner)
                contender = Thread(target=mark_contender)
                winner.start()
                self.assertTrue(winner_locked.wait(5))
                contender.start()
                self.assertTrue(contender_started.wait(5))
                self.assertFalse(
                    contender_finished.wait(0.25),
                    "direct contender did not block on the package marker row lock",
                )
                release_winner.set()
                winner.join(5)
                contender.join(5)

            self.assertFalse(winner.is_alive())
            self.assertFalse(contender.is_alive())
            self.assertFalse(errors, outcomes)
            self.assertTrue(outcomes.get("winner_won"), outcomes)
            self.assertEqual(outcomes.get("serialization_pgcode"), "40001")
            self.assertFalse(outcomes.get("contender_retry_won"), outcomes)
            with self.registry.cursor() as cursor:
                env = api.Environment(cursor, SUPERUSER_ID, {})
                package = env["service.package"].browse(fixture["package_id"])
                usages = env["package.usage"].browse(fixture["usage_ids"])
                self.assertEqual(package.qty, 2)
                self.assertEqual(set(usages.mapped("state")), {"draft"})
                self.assertEqual(
                    package.first_usage_checkin_id.id,
                    fixture["checkin_ids"][0],
                )
                self.assertEqual(
                    env["member.checkin.alert"].sudo().search_count(
                        [
                            ("checkin_id", "in", fixture["checkin_ids"]),
                            ("code", "=", "O5"),
                        ]
                    ),
                    1,
                )
        finally:
            release_winner.set()
