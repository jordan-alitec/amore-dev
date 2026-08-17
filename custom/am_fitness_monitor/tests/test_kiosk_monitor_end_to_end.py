from datetime import timedelta
import ast
from pathlib import Path
from threading import Event, Thread
from unittest.mock import patch
import uuid

from psycopg2.errors import SerializationFailure

from odoo import SUPERUSER_ID, api, fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestKioskMonitorEndToEnd(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.branch = cls.env["res.company"].create(
            {"name": "Task 18 Integration", "company_registry": "T18"}
        )
        cls.member = cls.env["res.partner"].create(
            {
                "name": "Task 18 Member",
                "membership": "TASK18-MEMBER",
                "branch_code": cls.branch.company_registry,
                "home_branch_code": cls.branch.company_registry,
                "customer_rank": 1,
                "tz": "UTC",
            }
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Task 18 Fitness Package",
                "detailed_type": "service",
                "am_type": "service",
                "division": "fitness",
                "class_period_type": "normal",
                "package_qty": 10,
                "qty_unit": "entry",
            }
        )
        today = fields.Date.today()
        cls.package = cls.env["service.package"].create(
            {
                "partner_id": cls.member.id,
                "product_id": cls.product.id,
                "state": "valid",
                "purchased_qty": 10,
                "qty": 10,
                "start_date": today - timedelta(days=1),
                "expiry_date": today + timedelta(days=30),
                "class_period_type": "normal",
                "usage_branch_ids": [(6, 0, cls.branch.ids)],
            }
        )
        cls.staff = cls.env["res.users"].create(
            {
                "name": "Task 18 Allow Gym Staff",
                "login": "task18-allow-gym-staff",
                "company_id": cls.branch.id,
                "company_ids": [(6, 0, cls.branch.ids)],
                "groups_id": [
                    (
                        6,
                        0,
                        [
                            cls.env.ref(
                                "am_fitness_monitor.group_kiosk_allow_gym"
                            ).id
                        ],
                    )
                ],
            }
        )
        cls.env["ir.config_parameter"].sudo().set_param(
            "am_fitness.max_active_bookings", "10"
        )

    def _orchestrator(self):
        return self.env["member.checkin"].with_context(
            am_fitness_kiosk_company_id=self.branch.id,
            am_fitness_kiosk_company_registry=self.branch.company_registry,
        )

    def _monitor(self, checkin=None):
        records = checkin or self.env["member.checkin"]
        return records.with_user(self.staff).with_company(self.branch)

    def _booking(self, start_at, state="booked"):
        fitness_class = self.env["fitness.class"].create(
            {
                "name": "Task 18 Class %s" % uuid.uuid4().hex[:8],
                "code": "T18-%s" % uuid.uuid4().hex[:8],
                "company_id": self.branch.id,
            }
        )
        studio = self.env["branch.studio"].create(
            {
                "name": "Task 18 Studio %s" % uuid.uuid4().hex[:8],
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
                "state": state,
            }
        )

    def _scan(self, scan_at, request_id=None):
        request_id = request_id or str(uuid.uuid4())
        result = self._orchestrator().submit_kiosk_scan(
            self.member,
            self.branch,
            request_id=request_id,
            scan_at=scan_at,
        )
        checkin = self.env["member.checkin"].search(
            [
                "|",
                ("request_id", "=", request_id),
                ("rescan_request_id", "=", request_id),
            ],
            limit=1,
        )
        return result, checkin

    def _effect_counts(self):
        domain = [("partner_id", "=", self.member.id)]
        return {
            "gym": self.env["gym.usage"].search_count(domain),
            "package": self.env["package.usage"].search_count(domain),
            "entry": self.env["gym.entry.log"].search_count(domain),
        }

    def test_normal_class_and_gym_flows_reach_monitor_projection(self):
        class_time = fields.Datetime.now() + timedelta(minutes=5)
        booking = self._booking(class_time)
        class_result, class_checkin = self._scan(fields.Datetime.now())

        self.assertEqual(class_result["status"], "success")
        self.assertEqual(class_checkin.result_code, "CLASS_CHECKIN_SUCCESS")
        self.assertEqual(class_checkin.version, 2)
        self.assertGreater(class_checkin.sync_sequence, 0)
        self.assertEqual(booking.state, "attended")
        self.assertTrue(booking.package_usage_id)
        class_detail = self._monitor(class_checkin).monitor_get_detail()
        self.assertEqual(class_detail["state"], "success")
        self.assertEqual(class_detail["result_code"], "CLASS_CHECKIN_SUCCESS")

        booking.state = "cancelled"
        gym_result, gym_checkin = self._scan(fields.Datetime.now())
        self.assertEqual(gym_result["status"], "success")
        self.assertEqual(gym_checkin.result_code, "GYM_CHECKIN_SUCCESS")
        self.assertTrue(gym_checkin.gym_entry_log_id)
        gym_usage = self.env["gym.usage"].search(
            [("partner_id", "=", self.member.id)]
        ).ensure_one()
        self.assertTrue(gym_usage.package_usage_id)
        self.assertEqual(gym_usage.service_package_id, self.package)
        gym_detail = self._monitor(gym_checkin).monitor_get_detail()
        self.assertEqual(gym_detail["result_code"], "GYM_CHECKIN_SUCCESS")
        self.assertEqual(gym_detail["version"], 2)

    def test_monitor_projects_earliest_linked_class_or_late_pt_activity(self):
        now = fields.Datetime.now()
        class_booking = self._booking(now + timedelta(hours=2))
        pt_product = self.env["product.product"].create(
            {
                "name": "Task 18 Projection PT Package",
                "detailed_type": "service",
                "am_type": "service",
                "division": "pt",
                "package_qty": 3,
                "qty_unit": "entry",
                "required_fitness_package": False,
            }
        )
        today = fields.Date.today()
        self.env["service.package"].create(
            {
                "partner_id": self.member.id,
                "product_id": pt_product.id,
                "state": "valid",
                "purchased_qty": 3,
                "qty": 3,
                "start_date": today - timedelta(days=1),
                "expiry_date": today + timedelta(days=30),
            }
        )
        trainer = self.env["hr.employee"].create(
            {
                "name": "Task 18 Projection Trainer",
                "company_id": self.branch.id,
                "trainer_booking": True,
            }
        )
        pt_booking = self.env["trainer.booking"].create(
            {
                "partner_id": self.member.id,
                "trainer_id": trainer.id,
                "datetime_start": now - timedelta(minutes=20),
                "datetime_end": now + timedelta(minutes=40),
                "company_id": self.branch.id,
                "state": "book",
            }
        )
        checkin = self.env["member.checkin"].create(
            {
                "partner_id": self.member.id,
                "company_id": self.branch.id,
                "state": "success",
                "checkin_type": "pt",
                "result_code": "PT_CHECKIN_SUCCESS",
                "class_booking_ids": [(6, 0, class_booking.ids)],
                "trainer_booking_ids": [(6, 0, pt_booking.ids)],
            }
        )

        detail = self._monitor(checkin).monitor_get_detail()

        self.assertEqual(
            detail["next_activity"],
            {
                "type": "pt",
                "name": "Personal Training",
                "start_at": pt_booking.datetime_start,
            },
        )
        self.assertNotIn("minutes_late", detail)

    def test_monitor_projects_r1_class_without_effect_relation(self):
        start_at = fields.Datetime.now() - timedelta(minutes=20)
        booking = self._booking(start_at)
        checkin = self.env["member.checkin"].create(
            {
                "partner_id": self.member.id,
                "company_id": self.branch.id,
                "state": "blocked",
                "checkin_type": "class",
                "result_code": "R1_CLASS_LATE",
                "origin_block_code": "R1_CLASS_LATE",
                "r1_class_booking_id": booking.id,
            }
        )

        detail = self._monitor(checkin).monitor_get_detail()

        self.assertEqual(detail["next_activity"]["type"], "class")
        self.assertEqual(
            detail["next_activity"]["name"],
            booking.class_schedule_id.class_id.name,
        )
        self.assertEqual(detail["next_activity"]["start_at"], start_at)

    def test_monitor_projects_no_activity_for_unlinked_checkin(self):
        checkin = self.env["member.checkin"].create(
            {
                "partner_id": self.member.id,
                "company_id": self.branch.id,
                "state": "success",
                "checkin_type": "gym",
                "result_code": "GYM_CHECKIN_SUCCESS",
            }
        )

        detail = self._monitor(checkin).monitor_get_detail()

        self.assertFalse(detail["next_activity"])

    def test_executed_workflow_logs_exclude_runtime_sentinels(self):
        sentinels = (
            "TASK18-PII-NAME-SENTINEL",
            "TASK18-PII-MEMBER-SENTINEL",
            "18181818-1818-4818-8818-181818181818",
            "987654.32",
        )
        self.member.write(
            {"name": sentinels[0], "membership": sentinels[1]}
        )
        self.package.tendered_amount = 987654.32

        with self.assertLogs("odoo.addons", level="DEBUG") as captured:
            result, _checkin = self._scan(
                fields.Datetime.now(), request_id=sentinels[2]
            )

        self.assertEqual(result["status"], "success")
        output = "\n".join(captured.output)
        for sentinel in sentinels:
            with self.subTest(sentinel=sentinel):
                self.assertNotIn(sentinel, output)

    def test_r1_public_allow_physical_rescan_preserves_full_audit(self):
        scan_at = fields.Datetime.now()
        booking = self._booking(scan_at - timedelta(minutes=20))
        self.member.birthdate = fields.Date.today().replace(year=1990)
        effects_before = self._effect_counts()
        qty_before = self.package.qty

        blocked_result, checkin = self._scan(scan_at)
        checkin.invalidate_recordset()
        self.assertEqual(blocked_result["status"], "blocked")
        self.assertEqual(checkin.state, "blocked")
        self.assertEqual(checkin.version, 2)
        blocked_sequence = checkin.sync_sequence
        self.assertTrue(checkin.alert_ids.filtered(lambda alert: alert.code == "O2"))

        granted = self._monitor(checkin).action_allow_gym(checkin.version)
        checkin.invalidate_recordset()
        self.assertEqual(granted["state"], "waiting_rescan")
        self.assertEqual(checkin.version, 3)
        self.assertGreater(checkin.sync_sequence, blocked_sequence)
        granted_sequence = checkin.sync_sequence
        self.assertEqual(checkin.allow_gym_granted_by_id, self.staff)
        self.assertEqual(self._effect_counts(), effects_before)
        self.assertEqual(self.package.qty, qty_before)

        rescan_id = str(uuid.uuid4())
        result, rescanned = self._scan(scan_at + timedelta(seconds=1), rescan_id)
        checkin.invalidate_recordset()
        self.assertEqual(result["status"], "success")
        self.assertEqual(rescanned, checkin)
        self.assertEqual(checkin.state, "success")
        self.assertEqual(checkin.result_code, "GYM_CHECKIN_SUCCESS")
        self.assertEqual(checkin.origin_block_code, "R1_CLASS_LATE")
        self.assertEqual(checkin.allow_gym_state, "consumed")
        self.assertEqual(checkin.version, 4)
        self.assertGreater(checkin.sync_sequence, granted_sequence)
        self.assertTrue(checkin.allow_gym_consumed_at)
        self.assertEqual(checkin.rescan_request_id, rescan_id)
        self.assertEqual(booking.state, "booked")
        self.assertFalse(booking.member_check_in_time)
        self.assertEqual(
            self._effect_counts(),
            {"gym": 1, "package": 1, "entry": 1},
        )
        self.assertEqual(self.package.qty, qty_before - 1)
        self.assertTrue(checkin.alert_ids.filtered(lambda alert: alert.code == "O2"))
        detail = self._monitor(checkin).monitor_get_detail()
        self.assertEqual(detail["origin_block_code"], "R1_CLASS_LATE")
        self.assertEqual(detail["allow_gym_state"], "consumed")
        self.assertEqual(detail["version"], 4)

    def test_public_rescan_rolls_back_partial_effect_without_consuming_grant(self):
        scan_at = fields.Datetime.now()
        self._booking(scan_at - timedelta(minutes=20))
        _blocked, checkin = self._scan(scan_at)
        self._monitor(checkin).action_allow_gym(checkin.version)
        checkin.invalidate_recordset()
        effects_before = self._effect_counts()
        model_type = type(self.env["member.checkin"])

        def partial_effect(record, package, scan_at=None):
            record.env["gym.entry.log"].create(
                {
                    "partner_id": record.partner_id.id,
                    "branch_id": record.company_id.id,
                    "service_package_id": package.id,
                    "entry_time": scan_at,
                }
            )
            raise RuntimeError("task18 forced failure")

        with patch.object(model_type, "_perform_gym_effect", autospec=True) as effect:
            effect.side_effect = partial_effect
            with self.assertRaisesRegex(RuntimeError, "task18 forced failure"):
                self._scan(scan_at + timedelta(seconds=1))

        checkin.invalidate_recordset()
        self.assertEqual(checkin.state, "waiting_rescan")
        self.assertEqual(checkin.allow_gym_state, "granted")
        self.assertFalse(checkin.allow_gym_consumed_at)
        self.assertFalse(checkin.rescan_request_id)
        self.assertEqual(self._effect_counts(), effects_before)

    def test_sync_recovers_final_state_when_transition_events_are_lost(self):
        scan_at = fields.Datetime.now()
        self._booking(scan_at - timedelta(minutes=20))
        _blocked, checkin = self._scan(scan_at)
        old_cursor = checkin.sync_sequence
        bus_type = type(self.env["bus.bus"])

        with patch.object(bus_type, "_sendone", return_value=None):
            self._monitor(checkin).action_allow_gym(checkin.version)
            self._scan(scan_at + timedelta(seconds=1))

        checkin.invalidate_recordset()
        page = self._monitor().monitor_sync(
            self.branch.id, after_sequence=old_cursor, limit=200
        )
        recovered = [
            item for item in page["items"] if item["checkin_id"] == checkin.id
        ]
        self.assertEqual(len(recovered), 1)
        self.assertEqual(recovered[0]["state"], "success")
        self.assertEqual(recovered[0]["allow_gym_state"], "consumed")
        self.assertEqual(recovered[0]["result_code"], "GYM_CHECKIN_SUCCESS")
        self.assertGreater(page["next_sequence"], old_cursor)
        self.assertFalse(page["has_more"])

    def test_removing_completed_booking_retains_checkin_alert_and_audit(self):
        booking = self._booking(fields.Datetime.now() - timedelta(hours=1), "attended")
        checkin = self.env["member.checkin"].create(
            {
                "partner_id": self.member.id,
                "company_id": self.branch.id,
                "state": "success",
                "checkin_type": "class",
                "result_code": "CLASS_CHECKIN_SUCCESS",
                "class_booking_id": booking.id,
                "class_booking_ids": [(6, 0, booking.ids)],
                "version": 2,
            }
        )
        alert = self.env["member.checkin.alert"].sudo().create(
            {
                "checkin_id": checkin.id,
                "code": "O2",
                "severity": "orange",
                "staff_message": "Member birthday today.",
                "safe_details": {"birthday_today": True},
                "occurrence_key": "checkin:%s:O2:task18-retention" % checkin.id,
            }
        )
        audit = (checkin.result_code, checkin.version, checkin.sync_sequence)

        booking.button_remove_booking()

        self.assertFalse(booking.exists())
        self.assertTrue(checkin.exists())
        self.assertTrue(alert.exists())
        checkin.invalidate_recordset()
        self.assertEqual(
            (checkin.result_code, checkin.version, checkin.sync_sequence), audit
        )
        self.assertFalse(checkin.class_booking_id)
        self.assertFalse(checkin.class_booking_ids)


@tagged("post_install", "-at_install")
class TestPublicAllowGymConcurrency(TransactionCase):
    def _create_fixture(self):
        unique = uuid.uuid4().hex
        with self.registry.cursor() as cursor:
            env = api.Environment(cursor, SUPERUSER_ID, {})
            branch = env.company
            member = env["res.partner"].create(
                {
                    "name": "Task 18 Race Member %s" % unique,
                    "membership": "T18-RACE-%s" % unique,
                    "customer_rank": 1,
                }
            )
            product = env["product.product"].create(
                {
                    "name": "Task 18 Race Package %s" % unique,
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
            group = env.ref("am_fitness_monitor.group_kiosk_allow_gym")
            user = env["res.users"].create(
                {
                    "name": "Task 18 Race Staff %s" % unique,
                    "login": "task18-race-%s" % unique,
                    "company_id": branch.id,
                    "company_ids": [(6, 0, branch.ids)],
                    "groups_id": [(6, 0, group.ids)],
                }
            )
            checkin = env["member.checkin"].create(
                {
                    "partner_id": member.id,
                    "company_id": branch.id,
                    "state": "blocked",
                    "checkin_type": "class",
                    "result_code": "R1_CLASS_LATE",
                    "origin_block_code": "R1_CLASS_LATE",
                    "allow_gym_state": "none",
                    "version": 2,
                }
            )
            fixture = {
                "branch_id": branch.id,
                "member_id": member.id,
                "product_id": product.id,
                "package_id": package.id,
                "user_id": user.id,
                "staff_partner_id": user.partner_id.id,
                "checkin_id": checkin.id,
                "version": checkin.version,
                "sequence": checkin.sync_sequence,
            }
            cursor.commit()
        return fixture

    def _cleanup(self, fixture):
        with self.registry.cursor() as cursor:
            env = api.Environment(cursor, SUPERUSER_ID, {})
            cursor.execute(
                "DELETE FROM member_checkin_alert WHERE checkin_id = %s",
                [fixture["checkin_id"]],
            )
            cursor.execute(
                "DELETE FROM member_checkin WHERE id = %s", [fixture["checkin_id"]]
            )
            env["res.users"].browse(fixture["user_id"]).unlink()
            env["res.partner"].browse(fixture["staff_partner_id"]).exists().unlink()
            env["service.package"].browse(fixture["package_id"]).unlink()
            env["res.partner"].browse(fixture["member_id"]).unlink()
            env["product.product"].browse(fixture["product_id"]).unlink()
            cursor.commit()

    def test_two_public_allow_clicks_have_one_winner_and_one_stale_rejection(self):
        fixture = self._create_fixture()
        first_locked = Event()
        second_started = Event()
        second_finished = Event()
        release_first = Event()
        outcomes = []
        errors = []
        model_type = type(self.env["member.checkin"])
        original_lock = model_type._lock_for_update

        def coordinated_lock(record):
            result = original_lock(record)
            if record.env.context.get("task18_first_allow"):
                first_locked.set()
                release_first.wait(5)
            return result

        def dispatch(context_flag):
            with self.registry.cursor() as cursor:
                env = api.Environment(
                    cursor,
                    fixture["user_id"],
                    {
                        "allowed_company_ids": [fixture["branch_id"]],
                        context_flag: True,
                    },
                )
                result = env["member.checkin"].browse(
                    fixture["checkin_id"]
                ).action_allow_gym(fixture["version"])
                cursor.commit()
                return result

        def click(context_flag, is_second=False):
            if is_second:
                second_started.set()
            try:
                outcomes.append(dispatch(context_flag))
            except SerializationFailure:
                try:
                    outcomes.append(dispatch("task18_retry_allow"))
                except UserError as error:
                    errors.append(str(error))
            except UserError as error:
                errors.append(str(error))
            finally:
                if is_second:
                    second_finished.set()

        try:
            with patch.object(model_type, "_lock_for_update", coordinated_lock):
                first = Thread(target=click, args=("task18_first_allow",))
                second = Thread(
                    target=click, args=("task18_second_allow", True)
                )
                first.start()
                self.assertTrue(first_locked.wait(5))
                second.start()
                self.assertTrue(second_started.wait(5))
                self.assertFalse(second_finished.wait(0.25))
                release_first.set()
                first.join(10)
                second.join(10)

            self.assertFalse(first.is_alive())
            self.assertFalse(second.is_alive())
            self.assertEqual(len(outcomes), 1)
            self.assertEqual(len(errors), 1)
            self.assertRegex(errors[0], "changed|already")
            with self.registry.cursor() as cursor:
                env = api.Environment(cursor, SUPERUSER_ID, {})
                checkin = env["member.checkin"].browse(fixture["checkin_id"])
                self.assertEqual(checkin.state, "waiting_rescan")
                self.assertEqual(checkin.allow_gym_state, "granted")
                self.assertEqual(checkin.version, fixture["version"] + 1)
                self.assertGreater(checkin.sync_sequence, fixture["sequence"])
                self.assertEqual(checkin.allow_gym_granted_by_id.id, fixture["user_id"])
                self.assertTrue(checkin.allow_gym_granted_at)
                self.assertEqual(checkin.allow_gym_package_id.id, fixture["package_id"])
                member_domain = [("partner_id", "=", fixture["member_id"])]
                self.assertFalse(env["gym.usage"].search(member_domain))
                self.assertFalse(env["package.usage"].search(member_domain))
                self.assertFalse(env["gym.entry.log"].search(member_domain))
        finally:
            release_first.set()
            self._cleanup(fixture)


@tagged("post_install", "-at_install")
class TestKioskMonitorLogPrivacy(TransactionCase):
    @staticmethod
    def _is_safe_log_argument(node):
        if isinstance(node, ast.Constant):
            return True
        if (
            isinstance(node, ast.Attribute)
            and node.attr == "__name__"
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Name)
            and node.value.func.id == "type"
        ):
            return True
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "len"
        ):
            return True
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "getattr"
            and len(node.args) == 3
            and isinstance(node.args[0], ast.Name)
            and node.args[0].id == "evaluator"
            and isinstance(node.args[1], ast.Constant)
            and node.args[1].value == "__name__"
            and isinstance(node.args[2], ast.Constant)
        ):
            return True
        if (
            isinstance(node, ast.Subscript)
            and isinstance(node.value, ast.Name)
            and node.value.id == "counts"
        ):
            return True
        return False

    def test_log_argument_checker_rejects_arbitrary_getattr_fields(self):
        unsafe = ast.parse("getattr(record, 'name')", mode="eval").body
        safe = ast.parse(
            "getattr(evaluator, '__name__', 'unknown')", mode="eval"
        ).body

        self.assertFalse(self._is_safe_log_argument(unsafe))
        self.assertTrue(self._is_safe_log_argument(safe))

    def test_executed_production_logs_use_structurally_safe_arguments(self):
        custom_root = Path(__file__).resolve().parents[2]
        relevant_files = [
            custom_root / "am_fitness" / "models" / "partner.py",
            custom_root / "am_fitness" / "models" / "gym_usage.py",
            custom_root / "am_fitness" / "models" / "service_package.py",
            custom_root / "am_operation" / "models" / "package_usage.py",
            custom_root / "am_operation" / "models" / "service_package.py",
            *[
                path
                for addon in ("am_fitness_kiosk", "am_fitness_monitor")
                for path in (custom_root / addon).rglob("*.py")
                if "tests" not in path.parts and "migrations" not in path.parts
            ],
        ]
        logger_calls = [
            (path, node)
            for path in relevant_files
            for node in ast.walk(ast.parse(path.read_text()))
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "_logger"
        ]

        for path, call in logger_calls:
            with self.subTest(path=str(path), call=ast.unparse(call)):
                self.assertTrue(call.args)
                self.assertIsInstance(call.args[0], ast.Constant)
                self.assertIsInstance(call.args[0].value, str)
                self.assertTrue(
                    all(self._is_safe_log_argument(arg) for arg in call.args[1:])
                )
                self.assertFalse(call.keywords)

    def test_production_logs_keep_the_explicit_sensitive_patterns_absent(self):
        custom_root = Path(__file__).resolve().parents[2]
        calls = "\n".join(
            ast.unparse(node)
            for addon in ("am_fitness_kiosk", "am_fitness_monitor")
            for path in (custom_root / addon).rglob("*.py")
            if "tests" not in path.parts and "migrations" not in path.parts
            for node in ast.walk(ast.parse(path.read_text()))
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "_logger"
        )
        forbidden = (
            "resolved member_number=%s partner=%s",
            "for partner %s",
            "Member %s has no valid",
            "Member {self.name}",
            "booking {booking.id}",
            "kiosk QR token: %s",
            "JSON payload in kiosk QR token: %s",
            "Check-in failed: %s', str(e)",
            '"checkin_id": self.id',
        )
        for value in forbidden:
            with self.subTest(value=value):
                self.assertNotIn(value, calls)
