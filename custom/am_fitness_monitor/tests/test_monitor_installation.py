import importlib.util
from pathlib import Path

from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMonitorInstallation(TransactionCase):
    def test_monitor_does_not_override_kiosk_owned_package_effect(self):
        monitor_root = Path(__file__).resolve().parents[1]
        init_source = (monitor_root / "models" / "__init__.py").read_text()
        effect_source = monitor_root / "models" / "service_package.py"

        self.assertNotIn("service_package", init_source)
        self.assertFalse(effect_source.exists())

    def test_monitor_owns_group_xml_ids_and_capability_implications(self):
        monitor = self.env.ref("am_fitness_monitor.group_kiosk_monitor")
        allow = self.env.ref("am_fitness_monitor.group_kiosk_allow_gym")
        financial = self.env.ref(
            "am_fitness_monitor.group_kiosk_financial_details"
        )

        self.assertIn(monitor, allow.implied_ids)
        self.assertIn(monitor, financial.implied_ids)
        self.assertFalse(self.env.ref("am_fitness_kiosk.group_kiosk_monitor", False))
        self.assertFalse(
            self.env.ref("am_fitness_kiosk.group_kiosk_allow_gym", False)
        )
        self.assertFalse(
            self.env.ref("am_fitness_kiosk.group_kiosk_financial_details", False)
        )

    def test_allow_group_xml_id_migration_preserves_membership_and_is_idempotent(self):
        migration_path = (
            Path(__file__).parents[1]
            / "migrations"
            / "16.0.0.0.0.4"
            / "pre-migrate.py"
        )
        spec = importlib.util.spec_from_file_location(
            "am_fitness_monitor_task14_migration", migration_path
        )
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)

        legacy_group = self.env["res.groups"].create(
            {"name": "Legacy Kiosk Allow Gym Review Fixture"}
        )
        self.env["ir.model.data"].create(
            {
                "module": "am_fitness_kiosk",
                "name": "group_kiosk_allow_gym",
                "model": "res.groups",
                "res_id": legacy_group.id,
                "noupdate": True,
            }
        )
        user = self.env["res.users"].create(
            {
                "name": "Legacy Allow Gym Member",
                "login": "legacy-allow-gym-review-member",
                "groups_id": [(6, 0, legacy_group.ids)],
            }
        )
        target = self.env.ref("am_fitness_monitor.group_kiosk_allow_gym")

        migration.migrate(self.env.cr, "16.0.0.0.0.3")
        migration.migrate(self.env.cr, "16.0.0.0.0.3")

        self.env.cr.execute(
            "SELECT COUNT(*) FROM ir_model_data "
            "WHERE module = 'am_fitness_kiosk' "
            "AND name = 'group_kiosk_allow_gym'"
        )
        self.assertEqual(self.env.cr.fetchone()[0], 0)
        self.env.cr.execute(
            "SELECT COUNT(*) FROM res_groups_users_rel WHERE gid = %s AND uid = %s",
            [target.id, user.id],
        )
        self.assertEqual(self.env.cr.fetchone()[0], 1)
