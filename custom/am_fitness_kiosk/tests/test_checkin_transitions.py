from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCheckinTransitions(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.branch = cls.env["res.company"].create(
            {"name": "Check-in Transition Branch"}
        )
        cls.member = cls.env["res.partner"].create(
            {
                "name": "Check-in Transition Member",
                "membership": "TRANSITION-TEST",
                "customer_rank": 1,
            }
        )

    def _create_checkin(self, **values):
        return self.env["member.checkin"].create(
            {
                "partner_id": self.member.id,
                "company_id": self.branch.id,
                **values,
            }
        )

    def test_legal_transitions_increment_version_once(self):
        checkin = self._create_checkin()
        created_sequence = checkin.sync_sequence

        checkin._transition(
            {"pending"},
            "blocked",
            expected_version=1,
            values={
                "checkin_type": "class",
                "result_code": checkin.RESULT_R1_CLASS_LATE,
                "origin_block_code": checkin.RESULT_R1_CLASS_LATE,
            },
        )
        blocked_sequence = checkin.sync_sequence
        self.assertEqual((checkin.state, checkin.version), ("blocked", 2))

        checkin._transition(
            {"blocked"},
            "waiting_rescan",
            expected_version=2,
            values={
                "checkin_type": "gym",
                "result_code": checkin.RESULT_R1_CLASS_LATE,
                "origin_block_code": checkin.RESULT_R1_CLASS_LATE,
                "allow_gym_state": "granted",
            },
        )
        waiting_sequence = checkin.sync_sequence
        self.assertEqual(
            (checkin.state, checkin.version), ("waiting_rescan", 3)
        )

        checkin._transition(
            {"waiting_rescan"},
            "success",
            expected_version=3,
            values={
                "result_code": checkin.RESULT_GYM_SUCCESS,
                "allow_gym_state": "consumed",
                "allow_gym_consumed_at": fields.Datetime.now(),
            },
        )

        self.assertEqual((checkin.state, checkin.version), ("success", 4))
        self.assertLess(created_sequence, blocked_sequence)
        self.assertLess(blocked_sequence, waiting_sequence)
        self.assertLess(waiting_sequence, checkin.sync_sequence)

    def test_stale_expected_version_is_rejected_without_mutation(self):
        checkin = self._create_checkin()
        original_sequence = checkin.sync_sequence

        with self.assertRaisesRegex(UserError, "changed"):
            checkin._transition(
                {"pending"}, "blocked", expected_version=checkin.version + 1
            )

        self.assertEqual((checkin.state, checkin.version), ("pending", 1))
        self.assertEqual(checkin.sync_sequence, original_sequence)

    def test_successful_checkin_cannot_return_to_pending(self):
        checkin = self._create_checkin(
            state="success",
            checkin_type="gym",
            result_code=self.env["member.checkin"].RESULT_GYM_SUCCESS,
        )

        with self.assertRaisesRegex(UserError, "not allowed"):
            checkin._transition(
                {"success"}, "pending", expected_version=checkin.version
            )

        self.assertEqual((checkin.state, checkin.version), ("success", 1))

    def test_pending_checkin_cannot_be_cancelled(self):
        checkin = self._create_checkin()

        with self.assertRaisesRegex(UserError, "not allowed"):
            checkin._transition(
                {"pending"}, "cancelled", expected_version=checkin.version
            )

        self.assertEqual((checkin.state, checkin.version), ("pending", 1))

    def test_waiting_rescan_can_be_cancelled_by_explicit_api_contract(self):
        checkin = self._create_checkin(
            state="waiting_rescan",
            checkin_type="gym",
            result_code=self.env["member.checkin"].RESULT_R1_CLASS_LATE,
            origin_block_code=self.env["member.checkin"].RESULT_R1_CLASS_LATE,
            allow_gym_state="granted",
        )

        checkin._transition(
            {"waiting_rescan"},
            "cancelled",
            expected_version=checkin.version,
            values={"allow_gym_state": "cancelled"},
        )

        self.assertEqual((checkin.state, checkin.version), ("cancelled", 2))

    def test_transition_publishes_only_minimal_monitor_payload(self):
        checkin = self._create_checkin()
        bus_model = type(self.env["bus.bus"])

        with patch.object(bus_model, "_sendone", autospec=True) as sendone:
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
            payload,
            {
                "checkin_id": checkin.id,
                "checkin_uuid": checkin.checkin_uuid,
                "branch_id": self.branch.id,
                "state": "blocked",
                "version": 2,
                "sync_sequence": checkin.sync_sequence,
            },
        )
