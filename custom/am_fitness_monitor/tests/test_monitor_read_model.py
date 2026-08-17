from datetime import timedelta
from threading import Event, Thread
from unittest.mock import patch

from psycopg2.errors import SerializationFailure

from odoo import SUPERUSER_ID, api, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMonitorReadModel(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.branch = cls.env["res.company"].create({"name": "Read Model Branch"})
        cls.other_branch = cls.env["res.company"].create({"name": "Read Model Other"})
        cls.member = cls.env["res.partner"].create(
            {"name": "Safe Monitor Member", "membership": "SAFE-MON"}
        )
        groups = cls.env.ref("am_fitness_monitor.group_kiosk_allow_gym")
        cls.user = cls.env["res.users"].create(
            {
                "name": "Read Model Staff",
                "login": "read-model-staff",
                "company_id": cls.branch.id,
                "company_ids": [(6, 0, cls.branch.ids)],
                "groups_id": [(6, 0, groups.ids)],
            }
        )
        cls.fitness_product = cls.env["product.product"].create(
            {
                "name": "Monitor Queue Fitness Package",
                "detailed_type": "service",
                "am_type": "service",
                "division": "fitness",
                "class_period_type": "normal",
                "package_qty": 10,
                "qty_unit": "entry",
            }
        )
        today = fields.Date.today()
        cls.gym_package = cls.env["service.package"].create(
            {
                "partner_id": cls.member.id,
                "product_id": cls.fitness_product.id,
                "state": "valid",
                "purchased_qty": 10,
                "qty": 10,
                "start_date": today - timedelta(days=1),
                "expiry_date": today + timedelta(days=30),
                "class_period_type": "normal",
                "usage_branch_ids": [(6, 0, cls.branch.ids)],
            }
        )
        cls.financial_only_user = cls.env["res.users"].create(
            {
                "name": "Monitor Financial Capability Only",
                "login": "monitor-financial-capability-only",
                "company_id": cls.branch.id,
                "company_ids": [(6, 0, cls.branch.ids)],
                "groups_id": [
                    (
                        6,
                        0,
                        [
                            cls.env.ref(
                                "am_fitness_monitor.group_kiosk_financial_details"
                            ).id
                        ],
                    )
                ],
            }
        )
        cls.financial_accounting_user = cls.env["res.users"].create(
            {
                "name": "Monitor Financial Accounting Staff",
                "login": "monitor-financial-accounting-staff",
                "company_id": cls.branch.id,
                "company_ids": [(6, 0, cls.branch.ids)],
                "groups_id": [
                    (
                        6,
                        0,
                        [
                            cls.env.ref(
                                "am_fitness_monitor.group_kiosk_financial_details"
                            ).id,
                            cls.env.ref("account.group_account_invoice").id,
                        ],
                    )
                ],
            }
        )
        cls.income_account = cls.env["account.account"].create(
            {
                "name": "Monitor Test Income",
                "code": "MONINC",
                "account_type": "income",
                "company_id": cls.branch.id,
            }
        )
        cls.receivable_account = cls.env["account.account"].create(
            {
                "name": "Monitor Test Receivable",
                "code": "MONREC",
                "account_type": "asset_receivable",
                "reconcile": True,
                "company_id": cls.branch.id,
            }
        )
        cls.member.with_company(cls.branch).property_account_receivable_id = (
            cls.receivable_account
        )
        cls.sale_journal = cls.env["account.journal"].create(
            {
                "name": "Monitor Test Sales",
                "code": "MONS",
                "type": "sale",
                "company_id": cls.branch.id,
            }
        )

    def _checkin(self, **values):
        values.setdefault("partner_id", self.member.id)
        values.setdefault("company_id", self.branch.id)
        return self.env["member.checkin"].create(values)

    def _model(self):
        return self.env["member.checkin"].with_user(self.user).with_company(
            self.branch
        )

    def _queue(self, limit=100, filters=None):
        return self._model().monitor_get_queue(
            self.branch.id, filters=filters, limit=limit
        )

    def _invoice(self, amount=10, move_type="out_invoice", state="posted"):
        invoice = self.env["account.move"].create(
            {
                "move_type": move_type,
                "partner_id": self.member.id,
                "company_id": self.branch.id,
                "journal_id": self.sale_journal.id,
                "invoice_date": fields.Date.today(),
                "invoice_date_due": fields.Date.today() + timedelta(days=1),
                "invoice_line_ids": [
                    (
                        0,
                        0,
                        {
                            "name": "Monitor invoice fixture",
                            "quantity": 1,
                            "price_unit": amount,
                            "account_id": self.income_account.id,
                        },
                    )
                ],
            }
        )
        if state == "posted":
            invoice.action_post()
        return invoice

    def test_queue_is_active_branch_scoped_limited_and_privacy_safe(self):
        stale = self._checkin(
            checkin_time=fields.Datetime.now() - timedelta(hours=25)
        )
        active = self._checkin(
            state="blocked",
            checkin_type="class",
            result_code="R1_CLASS_LATE",
            origin_block_code="R1_CLASS_LATE",
        )
        self._checkin(company_id=self.other_branch.id)

        response = self._queue()
        rows = response["items"]

        self.assertEqual([row["checkin_id"] for row in rows], [active.id])
        self.assertNotIn(stale.id, [row["checkin_id"] for row in rows])
        forbidden = {"membership", "email", "phone", "remarks", "invoice_rows"}
        self.assertFalse(forbidden.intersection(rows[0]))
        self.assertEqual(response["policy"], {"active_hours": 24, "page_size": 200})

    def test_projection_exposes_the_earliest_effective_package_expiry(self):
        today = fields.Date.today()
        self.gym_package.additional_days = 4
        checkin = self._checkin(
            state="failed",
            checkin_type="gym",
            result_code="CHECKIN_NOT_ALLOWED",
        )
        self.env["service.package"].create(
            {
                "partner_id": self.member.id,
                "product_id": self.fitness_product.id,
                "state": "new",
                "purchased_qty": 10,
                "qty": 10,
                "start_date": today + timedelta(days=31),
                "expiry_date": today + timedelta(days=60),
                "class_period_type": "normal",
                "usage_branch_ids": [(6, 0, self.branch.ids)],
            }
        )

        projection = checkin.with_user(self.user).with_company(
            self.branch
        )._monitor_safe_projection()

        self.assertEqual(
            projection["next_package_expiry"],
            today + timedelta(days=34),
        )

    def test_queue_batches_package_expiry_lookup(self):
        self._checkin(state="failed", result_code="CHECKIN_NOT_ALLOWED")
        self._checkin(state="failed", result_code="CHECKIN_NOT_ALLOWED")
        package_model = self.env["service.package"]
        package_class = type(package_model)
        original_search = package_class.search
        expiry_searches = []

        def tracked_search(recordset, domain, *args, **kwargs):
            if (
                ("product_id.division", "=", "fitness") in domain
                and ("state", "in", ["new", "valid", "extended"]) in domain
            ):
                expiry_searches.append(domain)
            return original_search(recordset, domain, *args, **kwargs)

        with patch.object(package_class, "search", new=tracked_search):
            self._queue(limit=2)

        self.assertEqual(len(expiry_searches), 1)

    def test_queue_prioritizes_only_live_r1_block_and_waiting_rescan(self):
        actionable = self._checkin(
            state="blocked",
            checkin_type="class",
            result_code="R1_CLASS_LATE",
            origin_block_code="R1_CLASS_LATE",
            allow_gym_state="none",
        )
        waiting = self._checkin(
            state="waiting_rescan",
            checkin_type="gym",
            result_code="R1_CLASS_LATE",
            origin_block_code="R1_CLASS_LATE",
            allow_gym_state="granted",
            allow_gym_expires_at=fields.Datetime.now() + timedelta(minutes=5),
        )
        expired_waiting = self._checkin(
            state="waiting_rescan",
            checkin_type="gym",
            result_code="R1_CLASS_LATE",
            origin_block_code="R1_CLASS_LATE",
            allow_gym_state="granted",
            allow_gym_expires_at=fields.Datetime.now() - timedelta(seconds=1),
        )
        non_r1 = self._checkin(
            state="failed",
            result_code="CHECKIN_NOT_ALLOWED",
            allow_gym_state="none",
        )
        cancelled = self._checkin(
            state="blocked",
            checkin_type="class",
            result_code="R1_CLASS_LATE",
            origin_block_code="R1_CLASS_LATE",
            allow_gym_state="cancelled",
        )
        expired = self._checkin(
            state="blocked",
            checkin_type="class",
            result_code="R1_CLASS_LATE",
            origin_block_code="R1_CLASS_LATE",
            allow_gym_state="expired",
        )

        rows = self._queue(limit=6)["items"]

        self.assertEqual(
            [row["checkin_id"] for row in rows[:2]],
            [waiting.id, actionable.id],
        )
        self.assertTrue(rows[1]["can_allow_gym"])
        self.assertFalse(rows[0]["can_allow_gym"])
        self.assertTrue(rows[0]["can_cancel_allow_gym"])
        self.assertFalse(rows[1]["can_cancel_allow_gym"])
        for row in rows[2:]:
            self.assertIn(
                row["checkin_id"],
                (expired_waiting.id, non_r1.id, cancelled.id, expired.id),
            )
            self.assertFalse(row["can_allow_gym"])

    def test_r1_without_a_branch_eligible_package_is_not_prioritized(self):
        self.gym_package.usage_branch_ids = [(6, 0, self.other_branch.ids)]
        r1_without_package = self._checkin(
            state="blocked",
            checkin_type="class",
            result_code="R1_CLASS_LATE",
            origin_block_code="R1_CLASS_LATE",
            allow_gym_state="none",
        )
        newer_regular = self._checkin(
            state="failed",
            result_code="CHECKIN_NOT_ALLOWED",
        )

        rows = self._queue(limit=2)["items"]

        self.assertEqual(
            [row["checkin_id"] for row in rows],
            [newer_regular.id, r1_without_package.id],
        )
        self.assertFalse(rows[1]["can_allow_gym"])

    def test_allow_gym_unavailable_reason_distinguishes_permission_and_package(self):
        monitor_only_user = self.env["res.users"].create(
            {
                "name": "Read Model Monitor Only",
                "login": "read-model-monitor-only",
                "company_id": self.branch.id,
                "company_ids": [(6, 0, self.branch.ids)],
                "groups_id": [
                    (
                        6,
                        0,
                        self.env.ref(
                            "am_fitness_monitor.group_kiosk_monitor"
                        ).ids,
                    )
                ],
            }
        )
        authorized_r1 = self._checkin(
            state="blocked",
            checkin_type="class",
            result_code="R1_CLASS_LATE",
            origin_block_code="R1_CLASS_LATE",
            allow_gym_state="none",
        )
        no_package_member = self.env["res.partner"].create(
            {"name": "Read Model No Package"}
        )
        no_package_r1 = self._checkin(
            partner_id=no_package_member.id,
            state="blocked",
            checkin_type="class",
            result_code="R1_CLASS_LATE",
            origin_block_code="R1_CLASS_LATE",
            allow_gym_state="none",
        )

        permission_projection = authorized_r1.with_user(
            monitor_only_user
        ).with_company(self.branch)._monitor_safe_projection()
        package_projection = no_package_r1.with_user(self.user).with_company(
            self.branch
        )._monitor_safe_projection()

        self.assertEqual(
            permission_projection["allow_gym_unavailable_reason"],
            "not_authorized",
        )
        self.assertEqual(
            package_projection["allow_gym_unavailable_reason"],
            "no_eligible_package",
        )

    def test_queue_never_calls_an_unbounded_member_checkin_search(self):
        model = self._model()
        model_class = type(model)
        original_search = model_class.search
        observed_limits = []

        def tracked_search(recordset, domain, *args, **kwargs):
            if recordset._name == "member.checkin":
                observed_limits.append(kwargs.get("limit"))
            return original_search(recordset, domain, *args, **kwargs)

        with patch.object(model_class, "search", tracked_search):
            model.monitor_get_queue(self.branch.id, limit=1)

        self.assertNotIn(None, observed_limits)

    def test_alert_items_include_only_unresolved_current_branch_checkins(self):
        self.branch.kiosk_monitor_active_hours = 48
        now = fields.Datetime.now()
        unresolved = self._checkin(
            state="failed",
            result_code="CHECKIN_NOT_ALLOWED",
            checkin_time=now,
        )
        acknowledged = self._checkin(
            state="failed",
            result_code="CHECKIN_NOT_ALLOWED",
            checkin_time=now - timedelta(minutes=1),
        )
        expired = self._checkin(
            state="failed",
            result_code="CHECKIN_NOT_ALLOWED",
            checkin_time=now - timedelta(hours=25),
        )
        other_branch = self._checkin(
            state="failed",
            result_code="CHECKIN_NOT_ALLOWED",
            company_id=self.other_branch.id,
            checkin_time=now,
        )
        for checkin, acknowledged_at in (
            (unresolved, False),
            (acknowledged, now),
            (expired, False),
            (other_branch, False),
        ):
            self.env["member.checkin.alert"].sudo().create(
                {
                    "checkin_id": checkin.id,
                    "code": "O2",
                    "severity": "orange",
                    "staff_message": "Member birthday today.",
                    "occurrence_key": "checkin:%s:O2:alert-items" % checkin.id,
                    "acknowledged_at": acknowledged_at,
                }
            )

        unfiltered = self._queue()
        filtered = self._queue(filters={"state": "success"})

        self.assertEqual(
            [row["checkin_id"] for row in unfiltered["alert_items"]],
            [unresolved.id],
        )
        self.assertEqual(
            [row["checkin_id"] for row in filtered["alert_items"]],
            [unresolved.id],
        )

    def test_queue_policy_exposes_short_long_windows_and_page_size_bounds(self):
        cases = ((6, 1), (48, 500))
        for active_hours, page_size in cases:
            with self.subTest(active_hours=active_hours, page_size=page_size):
                self.branch.write(
                    {
                        "kiosk_monitor_active_hours": active_hours,
                        "kiosk_monitor_sync_page_size": page_size,
                    }
                )
                self.assertEqual(
                    self._queue(limit=1)["policy"],
                    {"active_hours": active_hours, "page_size": page_size},
                )

    def test_queue_priority_uses_the_kiosk_owned_package_predicate(self):
        monitor_source = (
            __import__("pathlib").Path(__file__).resolve().parents[1]
            / "models"
            / "member_checkin.py"
        ).read_text()
        self.assertNotIn("FROM service_package package", monitor_source)
        self.assertIn("_usable_gym_package_exists_sql", monitor_source)

        today = fields.Date.today()
        cases = (
            ("valid", 1, today - timedelta(days=1), today + timedelta(days=30), self.branch, True),
            ("cancelled", 1, today - timedelta(days=1), today + timedelta(days=30), self.branch, False),
            ("valid", 0, today - timedelta(days=1), today + timedelta(days=30), self.branch, False),
            ("valid", 1, today + timedelta(days=1), today + timedelta(days=30), self.branch, False),
            ("valid", 1, today - timedelta(days=2), today - timedelta(days=1), self.branch, False),
            ("valid", 1, today - timedelta(days=1), today + timedelta(days=30), self.other_branch, False),
        )
        for index, (state, qty, start, expiry, package_branch, expected) in enumerate(cases):
            with self.subTest(case=index):
                member = self.env["res.partner"].create(
                    {"name": "Package Policy %s" % index}
                )
                package = self.env["service.package"].create(
                    {
                        "partner_id": member.id,
                        "product_id": self.fitness_product.id,
                        "state": state,
                        "purchased_qty": 3,
                        "qty": qty,
                        "start_date": start,
                        "expiry_date": expiry,
                        "usage_branch_ids": [(6, 0, package_branch.ids)],
                    }
                )
                r1 = self._checkin(
                    partner_id=member.id,
                    state="blocked",
                    checkin_type="class",
                    result_code="R1_CLASS_LATE",
                    origin_block_code="R1_CLASS_LATE",
                    allow_gym_state="none",
                )
                regular = self._checkin(
                    partner_id=member.id,
                    state="failed",
                    result_code="CHECKIN_NOT_ALLOWED",
                )
                rows = self._queue(limit=100)["items"]
                row_by_id = {row["checkin_id"]: row for row in rows}
                self.assertEqual(row_by_id[r1.id]["can_allow_gym"], expected)
                ordered_ids = [row["checkin_id"] for row in rows]
                if expected:
                    self.assertLess(ordered_ids.index(r1.id), ordered_ids.index(regular.id))
                else:
                    self.assertLess(ordered_ids.index(regular.id), ordered_ids.index(r1.id))
                (r1 | regular)._write_lifecycle_values(
                    {"checkin_time": fields.Datetime.now() - timedelta(hours=72)}
                )
                package.unlink()

    def test_sync_uses_strict_cursor_clamps_page_and_recovers_lost_event(self):
        rows = [self._checkin() for _index in range(3)]
        first = self._model().monitor_sync(self.branch.id, 0, 2)
        second = self._model().monitor_sync(
            self.branch.id, first["next_sequence"], 9999
        )
        self.assertEqual(
            [item["checkin_id"] for item in first["items"]],
            [rows[0].id, rows[1].id],
        )
        self.assertTrue(first["has_more"])
        self.assertEqual([item["checkin_id"] for item in second["items"]], [rows[2].id])
        self.assertFalse(second["has_more"])
        self.assertTrue(second["server_time"])

    def test_detail_has_safe_alerts_and_never_embeds_invoice_rows(self):
        checkin = self._checkin(
            state="failed",
            result_code="CHECKIN_NOT_ALLOWED",
            allow_gym_state="none",
        )
        self.env["member.checkin.alert"].sudo().create(
            {
                "checkin_id": checkin.id,
                "code": "O1",
                "severity": "orange",
                "staff_message": "Member has unpaid invoices.",
                "safe_details": {"invoice_count": 1, "has_overdue": False},
                "occurrence_key": "checkin:%s:O1:invoices" % checkin.id,
            }
        )
        detail = checkin.with_user(self.user).with_company(
            self.branch
        ).monitor_get_detail()
        self.assertFalse(detail["can_allow_gym"])
        self.assertEqual(detail["alerts"][0]["code"], "O1")
        self.assertNotIn("invoice_rows", detail)
        self.assertNotIn("membership", detail)
        self.assertNotIn("remarks", detail)

    def test_acknowledgement_is_branch_scoped_idempotent_and_content_immutable(self):
        checkin = self._checkin()
        alert = self.env["member.checkin.alert"].sudo().create(
            {
                "checkin_id": checkin.id,
                "code": "O2",
                "severity": "orange",
                "staff_message": "Member birthday today.",
                "safe_details": {"birthday_today": True},
                "occurrence_key": "checkin:%s:O2:birthday" % checkin.id,
            }
        )
        record = checkin.with_user(self.user).with_company(self.branch)
        original_version = checkin.version
        original_sequence = checkin.sync_sequence
        bus_model = type(self.env["bus.bus"])
        with patch.object(bus_model, "_sendone", autospec=True) as sendone:
            first = record.action_acknowledge_alert(alert.id)
            checkin.invalidate_recordset()
            first_version = checkin.version
            first_sequence = checkin.sync_sequence
            second = record.action_acknowledge_alert(alert.id)
        alert.invalidate_recordset()
        self.assertEqual(first, second)
        self.assertEqual(checkin.version, original_version + 1)
        self.assertGreater(checkin.sync_sequence, original_sequence)
        self.assertEqual(checkin.version, first_version)
        self.assertEqual(checkin.sync_sequence, first_sequence)
        sendone.assert_called_once()
        self.assertEqual(
            set(sendone.call_args.args[-1]),
            {"checkin_id", "checkin_uuid", "branch_id", "state", "version", "sync_sequence"},
        )
        self.assertTrue(first["alerts"][0]["acknowledged"])
        self.assertEqual(alert.acknowledged_by_id, self.user)
        self.assertTrue(alert.acknowledged_at)
        self.assertEqual(alert.staff_message, "Member birthday today.")

        other = self._checkin(company_id=self.other_branch.id)
        other_alert = self.env["member.checkin.alert"].sudo().create(
            {
                "checkin_id": other.id,
                "code": "O2",
                "severity": "orange",
                "staff_message": "Member birthday today.",
                "safe_details": {"birthday_today": True},
                "occurrence_key": "checkin:%s:O2:birthday" % other.id,
            }
        )
        with self.assertRaises(AccessError):
            record.action_acknowledge_alert(other_alert.id)

    def test_missed_ack_bus_event_is_recovered_by_parent_cursor(self):
        checkin = self._checkin()
        alert = self.env["member.checkin.alert"].sudo().create(
            {
                "checkin_id": checkin.id,
                "code": "O2",
                "severity": "orange",
                "staff_message": "Member birthday today.",
                "safe_details": {"birthday_today": True},
                "occurrence_key": "checkin:%s:O2:missed-bus" % checkin.id,
            }
        )
        first_client_cursor = checkin.sync_sequence
        checkin.with_user(self.user).with_company(
            self.branch
        ).action_acknowledge_alert(alert.id)

        recovered = self._model().monitor_sync(
            self.branch.id, first_client_cursor, limit=10
        )

        self.assertEqual([row["checkin_id"] for row in recovered["items"]], [checkin.id])
        self.assertTrue(recovered["items"][0]["alerts"][0]["acknowledged"])
        self.assertGreater(recovered["next_sequence"], first_client_cursor)

    def test_concurrent_acknowledgements_are_idempotent_across_transactions(self):
        with self.registry.cursor() as cursor:
            env = api.Environment(cursor, SUPERUSER_ID, {})
            user = env.ref("base.user_admin")
            branch = user.company_id
            member = env["res.partner"].create(
                {"name": "Concurrent Monitor Ack Member", "membership": "ACK-RACE"}
            )
            monitor_group = env.ref("am_fitness_monitor.group_kiosk_monitor")
            cursor.execute(
                "SELECT 1 FROM res_groups_users_rel WHERE gid = %s AND uid = %s",
                [monitor_group.id, user.id],
            )
            membership_existed = bool(cursor.fetchone())
            cursor.execute(
                "INSERT INTO res_groups_users_rel (gid, uid) VALUES (%s, %s) "
                "ON CONFLICT DO NOTHING",
                [monitor_group.id, user.id],
            )
            checkin = env["member.checkin"].create(
                {"partner_id": member.id, "company_id": branch.id}
            )
            alert = env["member.checkin.alert"].sudo().create(
                {
                    "checkin_id": checkin.id,
                    "code": "O2",
                    "severity": "orange",
                    "staff_message": "Member birthday today.",
                    "safe_details": {"birthday_today": True},
                    "occurrence_key": "checkin:%s:O2:concurrent" % checkin.id,
                }
            )
            fixture = {
                "branch_id": branch.id,
                "member_id": member.id,
                "user_id": user.id,
                "monitor_group_id": monitor_group.id,
                "membership_existed": membership_existed,
                "checkin_id": checkin.id,
                "alert_id": alert.id,
                "version": checkin.version,
                "sync_sequence": checkin.sync_sequence,
            }
            cursor.commit()

        first_locked = Event()
        release_first = Event()
        second_started = Event()
        second_finished = Event()
        outcomes = []
        errors = []

        def acknowledge(hold_lock=False):
            try:
                with self.registry.cursor() as cursor:
                    env = api.Environment(
                        cursor,
                        fixture["user_id"],
                        {"allowed_company_ids": [fixture["branch_id"]]},
                    )
                    if hold_lock:
                        cursor.execute(
                            "SELECT id FROM member_checkin "
                            "WHERE id = %s FOR UPDATE",
                            [fixture["checkin_id"]],
                        )
                        first_locked.set()
                        release_first.wait(5)
                    else:
                        first_locked.wait(5)
                        second_started.set()
                    result = env["member.checkin"].browse(
                        fixture["checkin_id"]
                    ).action_acknowledge_alert(fixture["alert_id"])
                    cursor.commit()
                    outcomes.append(result)
            except SerializationFailure:
                with self.registry.cursor() as cursor:
                    env = api.Environment(
                        cursor,
                        fixture["user_id"],
                        {"allowed_company_ids": [fixture["branch_id"]]},
                    )
                    result = env["member.checkin"].browse(
                        fixture["checkin_id"]
                    ).action_acknowledge_alert(fixture["alert_id"])
                    cursor.commit()
                    outcomes.append(result)
            except BaseException as error:
                errors.append(error)
            finally:
                if not hold_lock:
                    second_finished.set()

        try:
            threads = [
                Thread(target=acknowledge, kwargs={"hold_lock": True}),
                Thread(target=acknowledge),
            ]
            threads[0].start()
            self.assertTrue(first_locked.wait(5))
            threads[1].start()
            self.assertTrue(second_started.wait(5))
            self.assertFalse(
                second_finished.wait(0.25),
                "the second acknowledgement did not contend on the parent row",
            )
            release_first.set()
            for thread in threads:
                thread.join(10)
            self.assertFalse(any(thread.is_alive() for thread in threads))
            self.assertEqual(errors, [])
            self.assertEqual(len(outcomes), 2)
            acknowledged = [
                next(
                    alert
                    for alert in item["alerts"]
                    if alert["id"] == fixture["alert_id"]
                )
                for item in outcomes
            ]
            self.assertTrue(all(item["acknowledged"] for item in acknowledged))
            self.assertEqual(
                {item["acknowledged_at"] for item in acknowledged},
                {acknowledged[0]["acknowledged_at"]},
            )
            with self.registry.cursor() as cursor:
                env = api.Environment(cursor, SUPERUSER_ID, {})
                alert = env["member.checkin.alert"].browse(fixture["alert_id"])
                checkin = env["member.checkin"].browse(fixture["checkin_id"])
                self.assertEqual(alert.acknowledged_by_id.id, fixture["user_id"])
                self.assertEqual(alert.staff_message, "Member birthday today.")
                self.assertEqual(checkin.version, fixture["version"] + 1)
                self.assertGreater(checkin.sync_sequence, fixture["sync_sequence"])
        finally:
            release_first.set()
            with self.registry.cursor() as cursor:
                env = api.Environment(cursor, SUPERUSER_ID, {})
                cursor.execute(
                    "DELETE FROM member_checkin_alert WHERE id = %s",
                    [fixture["alert_id"]],
                )
                cursor.execute(
                    "DELETE FROM member_checkin WHERE id = %s",
                    [fixture["checkin_id"]],
                )
                if not fixture["membership_existed"]:
                    cursor.execute(
                        "DELETE FROM res_groups_users_rel WHERE gid = %s AND uid = %s",
                        [fixture["monitor_group_id"], fixture["user_id"]],
                    )
                env["res.partner"].browse(fixture["member_id"]).unlink()
                cursor.commit()

    def test_invoice_details_require_financial_capability(self):
        checkin = self._checkin()
        with self.assertRaises(AccessError):
            checkin.with_user(self.user).with_company(
                self.branch
            ).monitor_get_unpaid_invoice_details()

    def test_invoice_details_require_both_capability_and_accounting_acl(self):
        checkin = self._checkin()
        self._invoice()
        user_class = type(self.financial_only_user)
        original_has_group = user_class.has_group

        def without_accounting_groups(user, external_id):
            if user.id == self.financial_only_user.id and external_id in {
                "account.group_account_invoice",
                "account.group_account_readonly",
            }:
                return False
            return original_has_group(user, external_id)

        with patch.object(user_class, "has_group", without_accounting_groups):
            restricted = checkin.with_user(self.financial_only_user).with_company(
                self.branch
            )
            self.assertFalse(
                restricted.monitor_get_detail()["can_view_financial_details"]
            )
            with self.assertRaises(AccessError):
                restricted.monitor_get_unpaid_invoice_details()

        permitted = checkin.with_user(self.financial_accounting_user).with_company(
            self.branch
        )
        self.assertTrue(permitted.monitor_get_detail()["can_view_financial_details"])

    def test_invoice_details_are_live_company_scoped_rounded_and_capped(self):
        checkin = self._checkin()
        eligible = self.env["account.move"]
        for index in range(101):
            eligible |= self._invoice(amount=index + 1)
        self._invoice(amount=5, state="draft")
        self._invoice(amount=0)

        rows = checkin.with_user(self.financial_accounting_user).with_company(
            self.branch
        ).monitor_get_unpaid_invoice_details()

        self.assertEqual(len(rows), 100)
        self.assertEqual(
            set(rows[0]),
            {
                "invoice_number",
                "invoice_date",
                "due_date",
                "currency",
                "residual",
                "payment_state",
            },
        )
        self.assertTrue(all(row["residual"] > 0 for row in rows))
        self.assertTrue(all(row["currency"] == self.branch.currency_id.name for row in rows))
        self.assertTrue(
            set(row["invoice_number"] for row in rows).issubset(set(eligible.mapped("name")))
        )

    def test_public_allow_and_cancel_wrappers_enforce_displayed_version(self):
        checkin = self._checkin(
            state="blocked",
            checkin_type="class",
            result_code="R1_CLASS_LATE",
            origin_block_code="R1_CLASS_LATE",
            allow_gym_state="none",
        )
        record = checkin.with_user(self.user).with_company(self.branch)
        original_version = checkin.version

        with self.assertRaises(UserError):
            record.action_allow_gym(original_version + 1)
        granted = record.action_allow_gym(original_version)
        checkin.invalidate_recordset()
        self.assertEqual(granted["allow_gym_state"], "granted")
        self.assertEqual(granted["version"], original_version + 1)
        self.assertTrue(granted["can_cancel_allow_gym"])

        with self.assertRaises(UserError):
            record.action_cancel_allow_gym(original_version)
        cancelled = record.action_cancel_allow_gym(checkin.version)
        self.assertEqual(cancelled["allow_gym_state"], "cancelled")
        self.assertFalse(cancelled["can_allow_gym"])
        self.assertFalse(cancelled["can_cancel_allow_gym"])

    def test_monitor_settings_defaults_and_page_size_bounds(self):
        company = self.env["res.company"].create({"name": "Monitor Settings"})
        self.assertEqual(company.kiosk_monitor_active_hours, 24)
        self.assertEqual(company.kiosk_monitor_sync_page_size, 200)
        with self.assertRaises(UserError):
            company.kiosk_monitor_sync_page_size = 501
