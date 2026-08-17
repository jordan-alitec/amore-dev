from threading import Event, Thread

from odoo import SUPERUSER_ID, api
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCheckinSync(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.branch = cls.env["res.company"].create(
            {"name": "Check-in Sync Branch"}
        )
        cls.other_branch = cls.env["res.company"].create(
            {"name": "Other Check-in Sync Branch"}
        )
        cls.member = cls.env["res.partner"].create(
            {
                "name": "Check-in Sync Member",
                "membership": "SYNC-TEST",
                "customer_rank": 1,
            }
        )

    def _create_checkin(self, branch=None):
        return self.env["member.checkin"].create(
            {
                "partner_id": self.member.id,
                "company_id": (branch or self.branch).id,
            }
        )

    def test_create_and_update_sequences_are_monotonic(self):
        first = self._create_checkin()
        second = self._create_checkin()
        other_branch = self._create_checkin(self.other_branch)
        first_created_sequence = first.sync_sequence

        first._transition(
            {"pending"},
            "blocked",
            expected_version=1,
            values={
                "checkin_type": "class",
                "result_code": first.RESULT_R1_CLASS_LATE,
                "origin_block_code": first.RESULT_R1_CLASS_LATE,
            },
        )
        self.assertGreater(first_created_sequence, 0)
        self.assertLess(first_created_sequence, second.sync_sequence)
        self.assertLess(second.sync_sequence, other_branch.sync_sequence)
        self.assertLess(other_branch.sync_sequence, first.sync_sequence)
        self.assertEqual(
            set(first._monitor_invalidation_projection()),
            {
                "checkin_id",
                "checkin_uuid",
                "branch_id",
                "state",
                "version",
                "sync_sequence",
            },
        )

    def test_sync_sequence_allocation_is_serialized_across_transactions(self):
        first_allocated = Event()
        release_first = Event()
        second_started = Event()
        second_allocated = Event()
        sequences = {}
        errors = []

        def allocate_first():
            try:
                with self.registry.cursor() as cursor:
                    env = api.Environment(cursor, SUPERUSER_ID, {})
                    sequences["first"] = env[
                        "member.checkin"
                    ]._next_sync_sequence()
                    first_allocated.set()
                    release_first.wait(5)
            except BaseException as error:  # surfaced in the test thread
                errors.append(error)
                first_allocated.set()

        def allocate_second():
            first_allocated.wait(5)
            second_started.set()
            try:
                with self.registry.cursor() as cursor:
                    env = api.Environment(cursor, SUPERUSER_ID, {})
                    sequences["second"] = env[
                        "member.checkin"
                    ]._next_sync_sequence()
                    second_allocated.set()
            except BaseException as error:  # surfaced in the test thread
                errors.append(error)
                second_allocated.set()

        first_thread = Thread(target=allocate_first)
        second_thread = Thread(target=allocate_second)
        first_thread.start()
        second_thread.start()
        self.assertTrue(first_allocated.wait(5))
        self.assertTrue(second_started.wait(5))
        self.assertFalse(
            second_allocated.wait(0.25),
            "second transaction allocated before the first transaction ended",
        )

        release_first.set()
        first_thread.join(5)
        second_thread.join(5)

        self.assertFalse(first_thread.is_alive())
        self.assertFalse(second_thread.is_alive())
        self.assertFalse(errors, errors)
        self.assertLess(sequences["first"], sequences["second"])
