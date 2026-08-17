from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestLockerLifecycleAccess(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.branch = cls.env["res.company"].create(
            {"name": "Task 12 Access Branch", "company_registry": "T12-ACCESS"}
        )
        cls.config = cls.env["locker.branch.config"].create(
            {"company_id": cls.branch.id, "rows": 1, "columns": 1}
        )
        cls.member = cls.env["res.partner"].create(
            {"name": "Task 12 Access Member", "customer_rank": 1}
        )
        cls.locker = cls.env["branch.locker"].create(
            {
                "name": "Task 12 Access Locker",
                "branch_locker_config_id": cls.config.id,
                "partner_id": cls.member.id,
                "rental_start_date": fields.Date.today() - timedelta(days=10),
                "expiry_date": fields.Date.today() + timedelta(days=20),
            }
        )
        cls.order = cls.env["sale.order"].create({"partner_id": cls.member.id})
        cls.rental_product = cls.env["product.product"].create(
            {
                "name": "Task 12 Access Rental Product",
                "detailed_type": "service",
                "am_type": "service",
                "list_price": 10,
            }
        )
        cls.env["ir.config_parameter"].sudo().set_param(
            "locker.rental.product", str(cls.rental_product.id)
        )
        cls.ordinary_user = cls.env["res.users"].with_context(
            no_reset_password=True
        ).create(
            {
                "name": "Task 12 Ordinary Locker User",
                "login": "task12-ordinary-locker-user",
                "company_id": cls.branch.id,
                "company_ids": [(6, 0, cls.branch.ids)],
                "groups_id": [(6, 0, cls.env.ref("base.group_user").ids)],
            }
        )
        cls.authorized_user = cls.env["res.users"].with_context(
            no_reset_password=True
        ).create(
            {
                "name": "Task 12 Authorized Locker User",
                "login": "task12-authorized-locker-user",
                "email": "task12-authorized@example.test",
                "company_id": cls.branch.id,
                "company_ids": [(6, 0, cls.branch.ids)],
                "groups_id": [
                    (
                        6,
                        0,
                        (
                            cls.env.ref("base.group_user")
                            | cls.env.ref(
                                "am_view_access.cap_locker_block_update_transfer"
                            )
                        ).ids,
                    )
                ],
            }
        )
        cls.rental_user = cls.env["res.users"].with_context(
            no_reset_password=True
        ).create(
            {
                "name": "Task 12 Rental Only User",
                "login": "task12-rental-only-user",
                "email": "task12-rental-only@example.test",
                "company_id": cls.branch.id,
                "company_ids": [(6, 0, cls.branch.ids)],
                "groups_id": [
                    (
                        6,
                        0,
                        (
                            cls.env.ref("base.group_user")
                            | cls.env.ref("am_operation.group_sales")
                            | cls.env.ref("am_view_access.cap_locker_rental")
                        ).ids,
                    )
                ],
            }
        )

    def test_ordinary_internal_user_cannot_write_authoritative_lifecycle_fields(self):
        with self.assertRaises(UserError):
            self.locker.with_user(self.ordinary_user).write(
                {"rental_start_date": fields.Date.today()}
            )
        with self.assertRaises(UserError):
            self.locker.with_user(self.ordinary_user).write(
                {"rental_order_id": self.order.id}
            )
        with self.assertRaises(UserError):
            self.locker.with_user(self.ordinary_user).with_context(
                _am_locker_rental_lifecycle_token="forged-client-token"
            ).write({"rental_order_id": self.order.id})

    def test_authorized_canonical_update_can_change_lifecycle(self):
        changed_expiry = self.locker.expiry_date + timedelta(days=5)
        wizard = self.env["wiz.update.member.locker"].create(
            {
                "locker_id": self.locker.id,
                "partner_id": self.member.id,
                "expiry_date": changed_expiry,
                "blocked": False,
            }
        )

        wizard.with_user(self.authorized_user).action_confirm()
        self.locker.invalidate_recordset()

        self.assertEqual(self.locker.expiry_date, changed_expiry)

    def test_authorized_canonical_transfer_can_move_lifecycle(self):
        rental_start = self.locker.rental_start_date
        destination = self.env["branch.locker"].create(
            {
                "name": "Task 12 Authorized Transfer Destination",
                "branch_locker_config_id": self.config.id,
            }
        )
        wizard = self.env["wiz.transfer.locker"].create(
            {
                "current_locker_id": self.locker.id,
                "partner_id": self.member.id,
                "new_locker_id": destination.id,
            }
        )

        wizard.with_user(self.authorized_user).action_transfer()
        self.locker.invalidate_recordset()
        destination.invalidate_recordset()

        self.assertFalse(self.locker.partner_id)
        self.assertEqual(destination.partner_id, self.member)
        self.assertEqual(destination.rental_start_date, rental_start)

    def test_rental_only_user_can_confirm_and_cancel_canonical_sale_lifecycle(self):
        self.assertTrue(
            self.rental_user.has_group("am_view_access.cap_locker_rental")
        )
        self.assertFalse(
            self.rental_user.has_group(
                "am_view_access.cap_locker_block_update_transfer"
            )
        )
        original_start = self.locker.rental_start_date
        original_expiry = self.locker.expiry_date
        wizard = self.env["wiz.renew.rental"].create(
            {
                "locker_id": self.locker.id,
                "partner_id": self.member.id,
                "qty": 1,
            }
        )
        action = wizard.with_user(self.rental_user).action_confirm()
        order = self.env["sale.order"].browse(action["res_id"])

        order.with_user(self.rental_user).action_confirm()
        self.locker.invalidate_recordset()
        self.assertEqual(self.locker.rental_order_id, order)
        self.assertGreater(self.locker.expiry_date, original_expiry)

        order.with_user(self.rental_user).action_cancel()
        self.locker.invalidate_recordset()
        self.assertEqual(order.state, "cancel")
        self.assertEqual(self.locker.rental_start_date, original_start)
        self.assertEqual(self.locker.expiry_date, original_expiry)
        self.assertFalse(self.locker.rental_order_id)
