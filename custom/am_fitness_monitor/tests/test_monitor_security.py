from pathlib import Path

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, tagged


PUBLIC_MONITOR_METHODS = {
    "monitor_get_queue",
    "monitor_sync",
    "monitor_get_detail",
    "action_allow_gym",
    "action_cancel_allow_gym",
    "action_acknowledge_alert",
    "monitor_get_unpaid_invoice_details",
}


@tagged("post_install", "-at_install")
class TestMonitorSecurity(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.branch_a = cls.env["res.company"].create({"name": "Monitor A"})
        cls.branch_b = cls.env["res.company"].create({"name": "Monitor B"})
        cls.member = cls.env["res.partner"].create(
            {"name": "Monitor Security Member", "membership": "MON-SEC"}
        )
        cls.monitor_group = cls.env.ref("am_fitness_monitor.group_kiosk_monitor")
        cls.allow_group = cls.env.ref("am_fitness_monitor.group_kiosk_allow_gym")
        cls.financial_group = cls.env.ref(
            "am_fitness_monitor.group_kiosk_financial_details"
        )
        cls.monitor_user = cls.env["res.users"].create(
            {
                "name": "Monitor A Staff",
                "login": "monitor-a-staff",
                "company_id": cls.branch_a.id,
                "company_ids": [(6, 0, [cls.branch_a.id])],
                "groups_id": [(6, 0, [cls.monitor_group.id])],
            }
        )
        cls.plain_user = cls.env["res.users"].create(
            {
                "name": "Plain Staff",
                "login": "plain-monitor-staff",
                "company_id": cls.branch_a.id,
                "company_ids": [(6, 0, [cls.branch_a.id])],
                "groups_id": [(6, 0, [cls.env.ref("base.group_user").id])],
            }
        )
        cls.privileged_user = cls.env["res.users"].create(
            {
                "name": "Monitor A Privileged Staff",
                "login": "monitor-a-privileged-staff",
                "company_id": cls.branch_a.id,
                "company_ids": [(6, 0, [cls.branch_a.id, cls.branch_b.id])],
                "groups_id": [
                    (
                        6,
                        0,
                        [cls.allow_group.id, cls.financial_group.id],
                    )
                ],
            }
        )
        cls.checkin_a = cls.env["member.checkin"].create(
            {"partner_id": cls.member.id, "company_id": cls.branch_a.id}
        )
        cls.checkin_b = cls.env["member.checkin"].create(
            {"partner_id": cls.member.id, "company_id": cls.branch_b.id}
        )
        cls.alert_b = cls.env["member.checkin.alert"].sudo().create(
            {
                "checkin_id": cls.checkin_b.id,
                "code": "O2",
                "severity": "orange",
                "staff_message": "Member birthday today.",
                "safe_details": {"birthday_today": True},
                "occurrence_key": "checkin:%s:O2:security" % cls.checkin_b.id,
            }
        )

    def test_monitor_addon_owns_exact_public_staff_contract_and_groups(self):
        for method in PUBLIC_MONITOR_METHODS:
            self.assertTrue(hasattr(self.env["member.checkin"], method), method)
        self.assertFalse(
            self.env.ref("am_fitness_kiosk.group_kiosk_allow_gym", False)
        )

    def test_kiosk_source_has_no_monitor_dependency_or_public_staff_contract(self):
        kiosk_root = Path(__file__).parents[2] / "am_fitness_kiosk"
        source = "\n".join(
            path.read_text()
            for path in kiosk_root.rglob("*")
            if path.suffix in {".py", ".xml"}
            and "tests" not in path.parts
            and "migrations" not in path.parts
        )
        self.assertNotIn("am_fitness_monitor", source)
        model_source = (kiosk_root / "models/member_checkin.py").read_text()
        for method in PUBLIC_MONITOR_METHODS:
            self.assertNotIn("def %s(" % method, model_source)

    def test_plain_internal_user_has_no_checkin_or_alert_access(self):
        checkins = self.env["member.checkin"].with_user(self.plain_user)
        alerts = self.env["member.checkin.alert"].with_user(self.plain_user)
        for model in (checkins, alerts):
            with self.assertRaises(AccessError):
                model.check_access_rights("read")

    def test_monitor_acl_is_read_only_and_record_rule_is_company_scoped(self):
        model = self.env["member.checkin"].with_user(self.monitor_user).with_company(
            self.branch_a
        )
        self.assertTrue(model.check_access_rights("read", raise_exception=False))
        for operation in ("create", "write", "unlink"):
            self.assertFalse(model.check_access_rights(operation, raise_exception=False))
        self.assertEqual(model.search([]), self.checkin_a)

    def test_every_public_read_rejects_other_and_allowed_but_not_current_branch(self):
        model = self.env["member.checkin"].with_user(self.privileged_user).with_company(
            self.branch_a
        )
        with self.assertRaises(AccessError):
            model.monitor_get_queue(self.branch_b.id)
        with self.assertRaises(AccessError):
            model.monitor_sync(self.branch_b.id)
        with self.assertRaises(AccessError):
            self.checkin_b.with_user(self.privileged_user).with_company(
                self.branch_a
            ).monitor_get_detail()
        cross_branch = self.checkin_b.with_user(self.privileged_user).with_company(
            self.branch_a
        )
        with self.assertRaises(AccessError):
            cross_branch.action_allow_gym(self.checkin_b.version)
        with self.assertRaises(AccessError):
            cross_branch.action_cancel_allow_gym(self.checkin_b.version)
        with self.assertRaises(AccessError):
            cross_branch.action_acknowledge_alert(self.alert_b.id)
        with self.assertRaises(AccessError):
            cross_branch.monitor_get_unpaid_invoice_details()

        with self.assertRaises(AccessError):
            model.monitor_get_queue(self.branch_b.id)

    def test_plain_internal_user_is_denied_by_every_public_rpc(self):
        model = self.env["member.checkin"].with_user(self.plain_user).with_company(
            self.branch_a
        )
        record = self.checkin_a.with_user(self.plain_user).with_company(self.branch_a)
        alert = self.env["member.checkin.alert"].sudo().create(
            {
                "checkin_id": self.checkin_a.id,
                "code": "O2",
                "severity": "orange",
                "staff_message": "Member birthday today.",
                "safe_details": {"birthday_today": True},
                "occurrence_key": "checkin:%s:O2:plain" % self.checkin_a.id,
            }
        )
        calls = (
            lambda: model.monitor_get_queue(self.branch_a.id),
            lambda: model.monitor_sync(self.branch_a.id),
            record.monitor_get_detail,
            lambda: record.action_allow_gym(record.version),
            lambda: record.action_cancel_allow_gym(record.version),
            lambda: record.action_acknowledge_alert(alert.id),
            record.monitor_get_unpaid_invoice_details,
        )
        for call in calls:
            with self.subTest(call=call), self.assertRaises(AccessError):
                call()

    def test_raw_bus_poll_and_production_test_rpcs_are_absent(self):
        self.assertNotIn("fitness.bus.wrapper", self.env.registry.models)
        booking = self.env["class.booking"]
        for method in (
            "get_kiosk_monitor_snapshot",
            "debug_checkin_data",
            "test_get_recent_checkins",
            "test_get_branch_checkins_flexible",
        ):
            self.assertFalse(hasattr(booking, method), method)

    def test_monitor_bus_channel_subscription_is_capability_and_branch_scoped(self):
        branch_a_channel = "kiosk.monitor.branch.%s" % self.branch_a.id
        branch_b_channel = "kiosk.monitor.branch.%s" % self.branch_b.id

        plain_channels = self.env["ir.websocket"].with_user(
            self.plain_user
        ).with_company(self.branch_a)._filter_kiosk_monitor_channels(
            [branch_a_channel]
        )
        monitor_channels = self.env["ir.websocket"].with_user(
            self.monitor_user
        ).with_company(self.branch_a)._filter_kiosk_monitor_channels(
            [branch_a_channel, branch_b_channel]
        )

        self.assertNotIn(branch_a_channel, plain_channels)
        self.assertIn(branch_a_channel, monitor_channels)
        self.assertNotIn(branch_b_channel, monitor_channels)

    def test_monitor_bus_filter_preserves_non_string_server_channels(self):
        server_channels = [self.monitor_user.partner_id, ("opaque", 7)]

        filtered = self.env["ir.websocket"].with_user(
            self.monitor_user
        ).with_company(self.branch_a)._filter_kiosk_monitor_channels(
            server_channels
        )

        self.assertEqual(filtered, server_channels)
