import importlib.util
from pathlib import Path

from odoo.tests.common import TransactionCase, tagged


ADDON_ROOT = Path(__file__).resolve().parents[1]
KIOSK_ROOT = ADDON_ROOT.parent / "am_fitness_kiosk"


def _load_migration(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


@tagged("post_install", "-at_install", "monitor_group_migration")
class TestMonitorGroupMigration(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.kiosk_migration = _load_migration(
            "am_fitness_kiosk_allow_group_migration",
            KIOSK_ROOT / "migrations" / "16.0.0.0.0.18" / "pre-migrate.py",
        )
        cls.monitor_migration = _load_migration(
            "am_fitness_monitor_allow_group_migration",
            ADDON_ROOT / "migrations" / "16.0.0.0.0.4" / "pre-migrate.py",
        )

    def _legacy_group(self, suffix):
        group = self.env["res.groups"].create(
            {"name": "Legacy Kiosk Allow Gym %s" % suffix}
        )
        self.env["ir.model.data"].create(
            {
                "module": "am_fitness_kiosk",
                "name": "group_kiosk_allow_gym",
                "model": "res.groups",
                "res_id": group.id,
                "noupdate": True,
            }
        )
        return group

    def _assert_group_relations(self, target, user, parent, implied):
        self.env.cr.execute(
            "SELECT COUNT(*) FROM res_groups_users_rel WHERE gid = %s AND uid = %s",
            [target.id, user.id],
        )
        self.assertEqual(self.env.cr.fetchone()[0], 1)
        self.env.cr.execute(
            "SELECT COUNT(*) FROM res_groups_implied_rel WHERE gid = %s AND hid = %s",
            [target.id, implied.id],
        )
        self.assertEqual(self.env.cr.fetchone()[0], 1)
        self.env.cr.execute(
            "SELECT COUNT(*) FROM res_groups_implied_rel WHERE gid = %s AND hid = %s",
            [parent.id, target.id],
        )
        self.assertEqual(self.env.cr.fetchone()[0], 1)

    def test_dependency_order_adopts_old_kiosk_layout_before_cleanup(self):
        current_data = self.env["ir.model.data"].search(
            [
                ("module", "=", "am_fitness_monitor"),
                ("name", "=", "group_kiosk_allow_gym"),
            ]
        ).ensure_one()
        current_data.name = "group_kiosk_allow_gym_parked_test"

        legacy = self._legacy_group("Dependency Order")
        implied = self.env["res.groups"].create({"name": "Legacy Implied Target"})
        parent = self.env["res.groups"].create({"name": "Legacy Implied Parent"})
        legacy.implied_ids = [(4, implied.id)]
        parent.implied_ids = [(4, legacy.id)]
        user = self.env["res.users"].create(
            {
                "name": "Legacy Allow Gym Upgrade User",
                "login": "legacy-allow-gym-upgrade-user",
                "groups_id": [(6, 0, legacy.ids)],
            }
        )

        self.kiosk_migration.migrate(self.env.cr, "16.0.0.0.0.17")
        self.kiosk_migration.migrate(self.env.cr, "16.0.0.0.0.17")
        self.assertFalse(
            self.env["ir.model.data"].search(
                [
                    ("module", "=", "am_fitness_kiosk"),
                    ("name", "=", "group_kiosk_allow_gym"),
                ]
            )
        )

        self.monitor_migration.migrate(self.env.cr, "16.0.0.0.0.3")
        self.monitor_migration.migrate(self.env.cr, "16.0.0.0.0.3")
        target_data = self.env["ir.model.data"].search(
            [
                ("module", "=", "am_fitness_monitor"),
                ("name", "=", "group_kiosk_allow_gym"),
            ]
        ).ensure_one()
        self.assertEqual(target_data.res_id, legacy.id)
        self.assertTrue(legacy.exists())
        self._assert_group_relations(legacy, user, parent, implied)

    def test_partial_dual_layout_merges_memberships_and_implied_edges(self):
        target = self.env.ref("am_fitness_monitor.group_kiosk_allow_gym")
        legacy = self._legacy_group("Partial Layout")
        implied = self.env["res.groups"].create({"name": "Partial Implied Target"})
        parent = self.env["res.groups"].create({"name": "Partial Implied Parent"})
        legacy.implied_ids = [(4, implied.id)]
        parent.implied_ids = [(4, legacy.id)]
        user = self.env["res.users"].create(
            {
                "name": "Partial Allow Gym Upgrade User",
                "login": "partial-allow-gym-upgrade-user",
                "groups_id": [(6, 0, legacy.ids)],
            }
        )

        self.monitor_migration.migrate(self.env.cr, "16.0.0.0.0.3")
        self.monitor_migration.migrate(self.env.cr, "16.0.0.0.0.3")

        self.assertFalse(legacy.exists())
        self._assert_group_relations(target, user, parent, implied)
