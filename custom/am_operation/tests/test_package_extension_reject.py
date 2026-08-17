# -*- coding: utf-8 -*-

from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install", "am_operation")
class TestPackageExtensionReject(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Extension = cls.env["package.extension"]
        cls.Wizard = cls.env["package.extension.reject.wizard"]

        cls.reason_standard = cls.env.ref(
            "am_operation.package_extension_reject_reason_no_name_itinerary"
        )
        cls.reason_other = cls.env.ref("am_operation.package_extension_reject_reason_other")

    def _create_extension(self):
        # package.extension has defaults for all required fields in this repo.
        return self.Extension.create({})

    def test_button_reject_opens_wizard_without_note(self):
        extension = self._create_extension()
        res = extension.button_reject()
        self.assertIsInstance(res, dict)
        self.assertEqual(res.get("res_model"), "package.extension.reject.wizard")
        self.assertEqual(res.get("target"), "new")

    def test_reject_with_standard_reason_writes_note(self):
        extension = self._create_extension()
        wizard = self.Wizard.create(
            {
                "extension_ids": [(6, 0, [extension.id])],
                "reject_reason_id": self.reason_standard.id,
            }
        )
        wizard.action_confirm_reject()
        extension.invalidate_recordset(["state", "note"])
        self.assertEqual(extension.state, "rejected")
        self.assertEqual(extension.note, self.reason_standard.name)

    def test_reject_with_others_requires_custom_reason(self):
        extension = self._create_extension()
        wizard = self.Wizard.create(
            {
                "extension_ids": [(6, 0, [extension.id])],
                "reject_reason_id": self.reason_other.id,
            }
        )
        with self.assertRaises(ValidationError):
            wizard.action_confirm_reject()

    def test_reject_with_others_writes_custom_reason(self):
        extension = self._create_extension()
        wizard = self.Wizard.create(
            {
                "extension_ids": [(6, 0, [extension.id])],
                "reject_reason_id": self.reason_other.id,
                "custom_reason": "Member provided incomplete details",
            }
        )
        wizard.action_confirm_reject()
        extension.invalidate_recordset(["state", "note"])
        self.assertEqual(extension.state, "rejected")
        self.assertEqual(extension.note, "Member provided incomplete details")

    def test_button_reject_with_context_note_rejects_directly(self):
        extension = self._create_extension()
        extension.with_context(package_extension_reject_note="Direct reject").button_reject()
        extension.invalidate_recordset(["state", "note"])
        self.assertEqual(extension.state, "rejected")
        self.assertEqual(extension.note, "Direct reject")

