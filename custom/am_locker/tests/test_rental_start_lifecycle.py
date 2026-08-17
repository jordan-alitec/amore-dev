from datetime import timedelta

from odoo import SUPERUSER_ID, fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestLockerRentalStartLifecycle(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.branch = cls.env["res.company"].create(
            {"name": "Task 12 Locker Branch", "company_registry": "T12-LKR"}
        )
        cls.branch.partner_id.tz = "Asia/Singapore"
        cls.config = cls.env["locker.branch.config"].create(
            {"company_id": cls.branch.id, "rows": 1, "columns": 2}
        )
        cls.member = cls.env["res.partner"].create(
            {"name": "Task 12 Locker Member", "customer_rank": 1}
        )
        cls.other_member = cls.env["res.partner"].create(
            {"name": "Task 12 Other Locker Member", "customer_rank": 1}
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Task 12 Locker Rental Product",
                "detailed_type": "service",
                "am_type": "service",
                "list_price": 10,
            }
        )
        cls.env["ir.config_parameter"].sudo().set_param(
            "locker.rental.product", str(cls.product.id)
        )

    def _locker(self, **values):
        vals = {
            "name": "Task 12 Lifecycle Locker",
            "branch_locker_config_id": self.config.id,
        }
        vals.update(values)
        return self.env["branch.locker"].create(vals)

    def _create_order(self, locker, partner=None, qty=1):
        action = locker.with_user(SUPERUSER_ID).create_order(
            partner or self.member, qty
        )
        return self.env["sale.order"].browse(action["res_id"])

    def test_new_confirmed_rental_sets_start_but_draft_changes_nothing(self):
        locker = self._locker()

        order = self._create_order(locker)

        self.assertFalse(locker.partner_id)
        self.assertFalse(locker.rental_start_date)
        self.assertFalse(locker.expiry_date)
        self.assertFalse(order.old_rental_start_date)

        order.with_user(SUPERUSER_ID).action_confirm()
        locker.invalidate_recordset()

        self.assertEqual(locker.partner_id, self.member)
        self.assertTrue(locker.rental_start_date)
        self.assertEqual(locker.expiry_date, order.new_expiry_date)

    def test_one_and_several_extensions_preserve_start_and_advance_expiry(self):
        start = fields.Date.today() - timedelta(days=100)
        locker = self._locker(
            partner_id=self.member.id,
            rental_start_date=start,
            expiry_date=fields.Date.today() + timedelta(days=10),
        )

        first = self._create_order(locker)
        first.with_user(SUPERUSER_ID).action_confirm()
        first_expiry = locker.expiry_date
        second = self._create_order(locker, qty=2)
        second.with_user(SUPERUSER_ID).action_confirm()
        locker.invalidate_recordset()

        self.assertEqual(locker.rental_start_date, start)
        self.assertGreater(first_expiry, first.old_expiry_date)
        self.assertGreater(locker.expiry_date, first_expiry)

    def test_cancellation_restores_previous_member_start_and_expiry(self):
        old_start = fields.Date.today() - timedelta(days=60)
        old_expiry = fields.Date.today() + timedelta(days=10)
        locker = self._locker(
            partner_id=self.member.id,
            rental_start_date=old_start,
            expiry_date=old_expiry,
        )
        order = self._create_order(locker)
        order.with_user(SUPERUSER_ID).action_confirm()

        order.with_user(SUPERUSER_ID).action_cancel()
        locker.invalidate_recordset()

        self.assertEqual(locker.partner_id, self.member)
        self.assertEqual(locker.rental_start_date, old_start)
        self.assertEqual(locker.expiry_date, old_expiry)

    def test_transfer_moves_full_rental_provenance_and_clears_source(self):
        start = fields.Date.today() - timedelta(days=60)
        expiry = fields.Date.today() + timedelta(days=10)
        source = self._locker(
            name="Task 12 Source Locker",
            partner_id=self.member.id,
            rental_start_date=start,
            expiry_date=expiry,
        )
        destination = self._locker(name="Task 12 Destination Locker")
        wizard = self.env["wiz.transfer.locker"].create(
            {
                "current_locker_id": source.id,
                "partner_id": self.member.id,
                "new_locker_id": destination.id,
            }
        )

        wizard.with_user(SUPERUSER_ID).action_transfer()
        source.invalidate_recordset()
        destination.invalidate_recordset()

        self.assertEqual(destination.partner_id, self.member)
        self.assertEqual(destination.rental_start_date, start)
        self.assertEqual(destination.expiry_date, expiry)
        self.assertFalse(source.partner_id)
        self.assertFalse(source.rental_start_date)
        self.assertFalse(source.expiry_date)

    def test_legacy_rental_and_manual_assignment_never_guess_a_start(self):
        legacy = self._locker(
            partner_id=self.member.id,
            expiry_date=fields.Date.today() + timedelta(days=10),
        )
        manual = self._locker(
            partner_id=self.other_member.id,
            expiry_date=fields.Date.today() + timedelta(days=5),
        )

        order = self._create_order(legacy)
        order.with_user(SUPERUSER_ID).action_confirm()
        legacy.invalidate_recordset()

        self.assertFalse(legacy.rental_start_date)
        self.assertFalse(manual.rental_start_date)

    def test_manual_member_reassignment_clears_existing_start(self):
        locker = self._locker(
            partner_id=self.member.id,
            rental_start_date=fields.Date.today() - timedelta(days=30),
            expiry_date=fields.Date.today() + timedelta(days=30),
        )
        wizard = self.env["wiz.update.member.locker"].create(
            {
                "locker_id": locker.id,
                "partner_id": self.other_member.id,
                "expiry_date": fields.Date.today() + timedelta(days=15),
            }
        )

        wizard.with_user(SUPERUSER_ID).action_confirm()
        locker.invalidate_recordset()

        self.assertEqual(locker.partner_id, self.other_member)
        self.assertFalse(locker.rental_start_date)
        self.assertFalse(locker.rental_order_id)

    def test_overlapping_extension_drafts_reject_stale_expiry_regression(self):
        start = fields.Date.today() - timedelta(days=90)
        initial_expiry = fields.Date.today() + timedelta(days=10)
        locker = self._locker(
            partner_id=self.member.id,
            rental_start_date=start,
            expiry_date=initial_expiry,
        )
        shorter = self._create_order(locker, qty=1)
        longer = self._create_order(locker, qty=3)

        longer.with_user(SUPERUSER_ID).action_confirm()
        approved_expiry = locker.expiry_date
        with self.assertRaises(UserError):
            shorter.with_user(SUPERUSER_ID).action_confirm()
        locker.invalidate_recordset()
        shorter.invalidate_recordset()

        self.assertEqual(locker.partner_id, self.member)
        self.assertEqual(locker.rental_start_date, start)
        self.assertEqual(locker.expiry_date, approved_expiry)
        self.assertGreater(approved_expiry, shorter.new_expiry_date)
        self.assertEqual(shorter.state, "draft")

    def test_competing_new_rental_draft_cannot_replace_approved_member(self):
        locker = self._locker()
        first = self._create_order(locker, partner=self.member)
        stale = self._create_order(locker, partner=self.other_member)

        first.with_user(SUPERUSER_ID).action_confirm()
        approved_start = locker.rental_start_date
        approved_expiry = locker.expiry_date
        with self.assertRaises(UserError):
            stale.with_user(SUPERUSER_ID).action_confirm()
        locker.invalidate_recordset()

        self.assertEqual(locker.partner_id, self.member)
        self.assertEqual(locker.rental_start_date, approved_start)
        self.assertEqual(locker.expiry_date, approved_expiry)

    def test_stale_cancellation_does_not_restore_over_newer_extension(self):
        start = fields.Date.today() - timedelta(days=90)
        locker = self._locker(
            partner_id=self.member.id,
            rental_start_date=start,
            expiry_date=fields.Date.today() + timedelta(days=10),
        )
        older = self._create_order(locker, qty=1)
        older.with_user(SUPERUSER_ID).action_confirm()
        newer = self._create_order(locker, qty=2)
        newer.with_user(SUPERUSER_ID).action_confirm()
        approved_expiry = locker.expiry_date

        older.with_user(SUPERUSER_ID).action_cancel()
        locker.invalidate_recordset()

        self.assertEqual(older.state, "cancel")
        self.assertEqual(locker.partner_id, self.member)
        self.assertEqual(locker.rental_start_date, start)
        self.assertEqual(locker.expiry_date, approved_expiry)

    def test_sequential_cancellation_skips_already_cancelled_predecessor(self):
        start = fields.Date.today() - timedelta(days=90)
        initial_expiry = fields.Date.today() + timedelta(days=10)
        locker = self._locker(
            partner_id=self.member.id,
            rental_start_date=start,
            expiry_date=initial_expiry,
        )
        older = self._create_order(locker, qty=1)
        older.with_user(SUPERUSER_ID).action_confirm()
        newer = self._create_order(locker, qty=2)
        newer.with_user(SUPERUSER_ID).action_confirm()

        older.with_user(SUPERUSER_ID).action_cancel()
        newer.with_user(SUPERUSER_ID).action_cancel()
        newer.with_user(SUPERUSER_ID).action_cancel()
        locker.invalidate_recordset()

        self.assertEqual(older.state, "cancel")
        self.assertEqual(newer.state, "cancel")
        self.assertEqual(locker.partner_id, self.member)
        self.assertEqual(locker.rental_start_date, start)
        self.assertEqual(locker.expiry_date, initial_expiry)
        self.assertFalse(locker.rental_order_id)

    def test_batch_cancellation_unwinds_every_cancelled_owner(self):
        start = fields.Date.today() - timedelta(days=90)
        initial_expiry = fields.Date.today() + timedelta(days=10)
        locker = self._locker(
            partner_id=self.member.id,
            rental_start_date=start,
            expiry_date=initial_expiry,
        )
        older = self._create_order(locker, qty=1)
        older.with_user(SUPERUSER_ID).action_confirm()
        newer = self._create_order(locker, qty=2)
        newer.with_user(SUPERUSER_ID).action_confirm()

        (older | newer).with_user(SUPERUSER_ID).action_cancel()
        locker.invalidate_recordset()

        self.assertEqual(set((older | newer).mapped("state")), {"cancel"})
        self.assertEqual(locker.partner_id, self.member)
        self.assertEqual(locker.rental_start_date, start)
        self.assertEqual(locker.expiry_date, initial_expiry)
        self.assertFalse(locker.rental_order_id)

    def test_cancelling_never_applied_draft_does_not_overwrite_current_rental(self):
        locker = self._locker()
        stale = self._create_order(locker, partner=self.member)
        current_start = fields.Date.today() - timedelta(days=5)
        current_expiry = fields.Date.today() + timedelta(days=30)
        locker.write(
            {
                "partner_id": self.other_member.id,
                "rental_start_date": current_start,
                "expiry_date": current_expiry,
            }
        )

        stale.with_user(SUPERUSER_ID).action_cancel()
        locker.invalidate_recordset()

        self.assertEqual(stale.state, "cancel")
        self.assertEqual(locker.partner_id, self.other_member)
        self.assertEqual(locker.rental_start_date, current_start)
        self.assertEqual(locker.expiry_date, current_expiry)

    def test_draft_confirmation_after_transfer_cannot_repopulate_source(self):
        start = fields.Date.today() - timedelta(days=60)
        expiry = fields.Date.today() + timedelta(days=20)
        source = self._locker(
            name="Task 12 Stale Draft Source",
            partner_id=self.member.id,
            rental_start_date=start,
            expiry_date=expiry,
        )
        destination = self._locker(name="Task 12 Stale Draft Destination")
        stale = self._create_order(source, qty=1)
        wizard = self.env["wiz.transfer.locker"].create(
            {
                "current_locker_id": source.id,
                "partner_id": self.member.id,
                "new_locker_id": destination.id,
            }
        )

        wizard.with_user(SUPERUSER_ID).action_transfer()
        with self.assertRaises(UserError):
            stale.with_user(SUPERUSER_ID).action_confirm()
        source.invalidate_recordset()
        destination.invalidate_recordset()

        self.assertFalse(source.partner_id)
        self.assertFalse(source.rental_start_date)
        self.assertFalse(source.expiry_date)
        self.assertEqual(destination.partner_id, self.member)
        self.assertEqual(destination.rental_start_date, start)
        self.assertEqual(destination.expiry_date, expiry)

    def test_cancelling_applied_order_after_transfer_removes_its_benefit(self):
        original_start = fields.Date.today() - timedelta(days=60)
        source = self._locker(
            name="Task 12 Cancel Transfer Source",
            partner_id=self.member.id,
            rental_start_date=original_start,
            expiry_date=fields.Date.today() + timedelta(days=10),
        )
        destination = self._locker(name="Task 12 Cancel Transfer Destination")
        order = self._create_order(source, qty=1)
        order.with_user(SUPERUSER_ID).action_confirm()
        approved_expiry = source.expiry_date
        wizard = self.env["wiz.transfer.locker"].create(
            {
                "current_locker_id": source.id,
                "partner_id": self.member.id,
                "new_locker_id": destination.id,
            }
        )
        wizard.with_user(SUPERUSER_ID).action_transfer()

        order.with_user(SUPERUSER_ID).action_cancel()
        source.invalidate_recordset()
        destination.invalidate_recordset()

        self.assertFalse(source.partner_id)
        self.assertFalse(source.rental_start_date)
        self.assertFalse(source.expiry_date)
        self.assertEqual(destination.partner_id, self.member)
        self.assertEqual(destination.rental_start_date, original_start)
        self.assertLess(destination.expiry_date, approved_expiry)
        self.assertEqual(destination.expiry_date, order.old_expiry_date)
        self.assertFalse(destination.rental_order_id)

    def test_transferred_predecessor_chain_unwinds_on_sequential_cancellation(self):
        original_start = fields.Date.today() - timedelta(days=90)
        original_expiry = fields.Date.today() + timedelta(days=10)
        source = self._locker(
            name="Task 12 Chained Transfer Source",
            partner_id=self.member.id,
            rental_start_date=original_start,
            expiry_date=original_expiry,
        )
        destination = self._locker(name="Task 12 Chained Transfer Destination")
        older = self._create_order(source, qty=1)
        older.with_user(SUPERUSER_ID).action_confirm()
        newer = self._create_order(source, qty=2)
        newer.with_user(SUPERUSER_ID).action_confirm()
        wizard = self.env["wiz.transfer.locker"].create(
            {
                "current_locker_id": source.id,
                "partner_id": self.member.id,
                "new_locker_id": destination.id,
            }
        )
        wizard.with_user(SUPERUSER_ID).action_transfer()

        newer.with_user(SUPERUSER_ID).action_cancel()
        older.with_user(SUPERUSER_ID).action_cancel()
        source.invalidate_recordset()
        destination.invalidate_recordset()
        older.invalidate_recordset()

        self.assertEqual(set((older | newer).mapped("state")), {"cancel"})
        self.assertFalse(source.partner_id)
        self.assertFalse(source.rental_start_date)
        self.assertFalse(source.expiry_date)
        self.assertFalse(source.rental_order_id)
        self.assertEqual(destination.partner_id, self.member)
        self.assertEqual(destination.rental_start_date, original_start)
        self.assertEqual(destination.expiry_date, original_expiry)
        self.assertFalse(destination.rental_order_id)
        self.assertEqual(older.locker_branch_id, destination)

    def test_already_cancelled_owner_is_unwound_idempotently(self):
        locker = self._locker()
        order = self._create_order(locker)
        order.with_user(SUPERUSER_ID).action_confirm()
        order.write({"state": "cancel"})

        order.with_user(SUPERUSER_ID).action_cancel()
        order.with_user(SUPERUSER_ID).action_cancel()
        locker.invalidate_recordset()

        self.assertEqual(order.state, "cancel")
        self.assertFalse(locker.partner_id)
        self.assertFalse(locker.rental_start_date)
        self.assertFalse(locker.expiry_date)
        self.assertFalse(locker.rental_order_id)

    def test_same_member_manual_expiry_change_clears_order_ownership(self):
        locker = self._locker()
        order = self._create_order(locker)
        order.with_user(SUPERUSER_ID).action_confirm()
        changed_expiry = order.new_expiry_date + timedelta(days=5)
        wizard = self.env["wiz.update.member.locker"].create(
            {
                "locker_id": locker.id,
                "partner_id": self.member.id,
                "expiry_date": changed_expiry,
                "blocked": False,
            }
        )

        wizard.with_user(SUPERUSER_ID).action_confirm()
        locker.invalidate_recordset()

        self.assertEqual(locker.partner_id, self.member)
        self.assertEqual(locker.expiry_date, changed_expiry)
        self.assertEqual(locker.rental_start_date, order.applied_rental_start_date)
        self.assertFalse(locker.rental_order_id)

    def test_same_member_manual_block_change_clears_order_ownership(self):
        locker = self._locker()
        order = self._create_order(locker)
        order.with_user(SUPERUSER_ID).action_confirm()
        wizard = self.env["wiz.update.member.locker"].create(
            {
                "locker_id": locker.id,
                "partner_id": self.member.id,
                "expiry_date": locker.expiry_date,
                "blocked": True,
            }
        )

        wizard.with_user(SUPERUSER_ID).action_confirm()
        locker.invalidate_recordset()

        self.assertTrue(locker.blocked)
        self.assertFalse(locker.rental_order_id)

    def test_same_member_manual_noop_preserves_order_ownership(self):
        locker = self._locker()
        order = self._create_order(locker)
        order.with_user(SUPERUSER_ID).action_confirm()
        wizard = self.env["wiz.update.member.locker"].create(
            {
                "locker_id": locker.id,
                "partner_id": self.member.id,
                "expiry_date": locker.expiry_date,
                "blocked": locker.blocked,
            }
        )

        wizard.with_user(SUPERUSER_ID).action_confirm()
        locker.invalidate_recordset()

        self.assertEqual(locker.rental_order_id, order)

    def test_confirmation_changes_roll_back_with_surrounding_transaction(self):
        locker = self._locker()
        order = self._create_order(locker)

        with self.assertRaises(UserError):
            with self.env.cr.savepoint():
                order.with_user(SUPERUSER_ID).action_confirm()
                raise UserError("force surrounding rollback")
        locker.invalidate_recordset()
        order.invalidate_recordset()

        self.assertEqual(order.state, "draft")
        self.assertFalse(locker.partner_id)
        self.assertFalse(locker.rental_start_date)
        self.assertFalse(locker.expiry_date)
