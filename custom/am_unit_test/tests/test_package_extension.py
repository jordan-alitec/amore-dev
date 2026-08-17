# -*- coding: utf-8 -*-

from odoo.exceptions import ValidationError
from odoo.tests.common import tagged
from unittest.mock import patch

from .common import AmUnitTestCase


@tagged("post_install", "-at_install", "am_unit_test")
class TestPackageExtensionReject(AmUnitTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.extension = cls.env["package.extension"].create({})
        cls.reason_standard = cls.env.ref(
            "am_operation.package_extension_reject_reason_no_name_itinerary"
        )
        cls.reason_other = cls.env.ref("am_operation.package_extension_reject_reason_other")

    def test_button_reject_opens_wizard_without_note(self):
        res = self.extension.button_reject()
        self.assertIsInstance(res, dict)
        self.assertEqual(res.get("res_model"), "package.extension.reject.wizard")
        self.assertEqual(res.get("target"), "new")

    def test_reject_with_standard_reason_writes_note(self):
        wizard = self.env["package.extension.reject.wizard"].create(
            {
                "extension_ids": [(6, 0, [self.extension.id])],
                "reject_reason_id": self.reason_standard.id,
            }
        )
        wizard.action_confirm_reject()
        self.extension.invalidate_recordset(["state", "note"])
        self.assertEqual(self.extension.state, "rejected")
        self.assertEqual(self.extension.note, self.reason_standard.name)

    def test_reject_with_others_requires_custom_reason(self):
        wizard = self.env["package.extension.reject.wizard"].create(
            {
                "extension_ids": [(6, 0, [self.extension.id])],
                "reject_reason_id": self.reason_other.id,
            }
        )
        with self.assertRaises(ValidationError):
            wizard.action_confirm_reject()

    def test_reject_with_others_writes_custom_reason(self):
        wizard = self.env["package.extension.reject.wizard"].create(
            {
                "extension_ids": [(6, 0, [self.extension.id])],
                "reject_reason_id": self.reason_other.id,
                "custom_reason": "Member provided incomplete details",
            }
        )
        wizard.action_confirm_reject()
        self.extension.invalidate_recordset(["state", "note"])
        self.assertEqual(self.extension.state, "rejected")
        self.assertEqual(self.extension.note, "Member provided incomplete details")

    def test_button_reject_with_context_note_rejects_directly(self):
        self.extension.with_context(package_extension_reject_note="Direct reject").button_reject()
        self.extension.invalidate_recordset(["state", "note"])
        self.assertEqual(self.extension.state, "rejected")
        self.assertEqual(self.extension.note, "Direct reject")


@tagged("post_install", "-at_install", "am_unit_test")
class TestPackageExtensionLifecycle(AmUnitTestCase):

    def test_button_approve_marks_extension_approved(self):
        extension = self.env["package.extension"].create({})
        with patch(
            "odoo.addons.am_fitness.models.package_extension.PackageExtension._execute_extension",
            return_value=None,
        ):
            extension.button_approve()
        extension.invalidate_recordset(["state", "user_id", "date"])

        self.assertEqual(extension.state, "approved")
        self.assertEqual(extension.user_id, self.env.user)
        self.assertTrue(extension.date)

    def test_button_cancel_marks_extension_cancelled(self):
        extension = self.env["package.extension"].create({})
        extension.write({"state": "approved"})
        extension.button_cancel()
        extension.invalidate_recordset(["state"])

        self.assertEqual(extension.state, "cancelled")

    def test_button_reset_returns_extension_to_new(self):
        extension = self.env["package.extension"].create({})
        extension.write({"state": "cancelled"})
        extension.button_reset()
        extension.invalidate_recordset(["state"])

        self.assertEqual(extension.state, "new")
