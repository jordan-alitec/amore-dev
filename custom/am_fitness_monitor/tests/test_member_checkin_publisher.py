from pathlib import Path
from unittest.mock import patch

from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMemberCheckinPublisher(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.branch = cls.env["res.company"].create(
            {"name": "Single Check-in Publisher Branch"}
        )
        cls.member = cls.env["res.partner"].create(
            {
                "name": "Single Check-in Publisher Member",
                "membership": "PUBLISHER-TEST",
                "customer_rank": 1,
            }
        )

    def test_kiosk_transition_is_the_only_six_key_bus_publication(self):
        bus_model = type(self.env["bus.bus"])

        with patch.object(bus_model, "_sendone", autospec=True) as sendone:
            checkin = self.env["member.checkin"].create(
                {
                    "partner_id": self.member.id,
                    "company_id": self.branch.id,
                }
            )
            checkin._transition(
                {"pending"},
                "blocked",
                expected_version=checkin.version,
                values={
                    "checkin_type": "class",
                    "result_code": checkin.RESULT_R1_CLASS_LATE,
                    "origin_block_code": checkin.RESULT_R1_CLASS_LATE,
                },
            )

        sendone.assert_called_once()
        _, channel, notification_type, payload = sendone.call_args.args
        self.assertEqual(channel, "kiosk.monitor.branch.%s" % self.branch.id)
        self.assertEqual(notification_type, "kiosk_monitor_checkin")
        self.assertEqual(
            set(payload),
            {
                "checkin_id",
                "checkin_uuid",
                "branch_id",
                "state",
                "version",
                "sync_sequence",
            },
        )
        self.assertNotEqual(channel, "fitness.checkin")

    def test_gym_entry_effect_does_not_publish_a_parallel_monitor_event(self):
        bus_model = type(self.env["bus.bus"])

        with patch.object(bus_model, "_sendone", autospec=True) as sendone:
            self.env["gym.entry.log"].create({"partner_id": self.member.id})

        sendone.assert_not_called()

    def test_no_production_python_retains_the_legacy_global_channel(self):
        custom_root = Path(__file__).parents[2]
        offenders = []
        for path in custom_root.rglob("*.py"):
            if "tests" in path.parts or "migrations" in path.parts:
                continue
            if "fitness.checkin" in path.read_text():
                offenders.append(str(path.relative_to(custom_root)))
        self.assertEqual(offenders, [])
