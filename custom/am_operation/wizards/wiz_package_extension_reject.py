# -*- coding: utf-8 -*-

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class PackageExtensionRejectWizard(models.TransientModel):
    _name = "package.extension.reject.wizard"
    _description = "Package Extension Reject Wizard"

    extension_ids = fields.Many2many(
        "package.extension",
        string="Package Extensions",
        required=True,
        readonly=True,
    )
    reject_reason_id = fields.Many2one(
        "package.extension.reject.reason",
        string="Rejection Reason",
        required=True,
        domain=[("active", "=", True)],
    )
    is_other = fields.Boolean(related="reject_reason_id.is_other", readonly=True)
    custom_reason = fields.Text(string="Custom Reason")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        active_model = self.env.context.get("active_model")
        active_ids = self.env.context.get("active_ids") or []
        if "extension_ids" in fields_list and active_model == "package.extension" and active_ids:
            res["extension_ids"] = [(6, 0, active_ids)]
        return res

    def action_confirm_reject(self):
        self.ensure_one()

        if not self.extension_ids:
            raise ValidationError("No package extension selected.")
        if not self.reject_reason_id:
            raise ValidationError("Please select a rejection reason.")

        if self.reject_reason_id.is_other:
            note = (self.custom_reason or "").strip()
            if not note:
                raise ValidationError('Custom reason is required when selecting "Others".')
        else:
            note = (self.reject_reason_id.name or "").strip()

        if not note:
            raise ValidationError("Rejection reason cannot be empty.")

        # Perform the real rejection via the existing button flow so downstream
        # overrides (e.g. mobile notifications) still run.
        self.extension_ids.with_context(package_extension_reject_note=note).button_reject()

        return {"type": "ir.actions.act_window_close"}

