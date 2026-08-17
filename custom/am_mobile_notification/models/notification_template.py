from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

import logging

_logger = logging.getLogger(__name__)


class MobileNotificationTemplate(models.Model):
    _name = "am.mobile.notification.template"
    _description = "Mobile Notification Template"
    _rec_name = "name"

    name = fields.Char(string="Name", required=True)
    code = fields.Char(
        string="Technical Code",
        required=True,
        help="Unique code used by business logic to select this template.",
    )
    body_template = fields.Char(
        string="Body",
        required=True,
        help="Main message body using Python format style, e.g. "
        "'Your class booking for {class_name} at {branch_name} has been confirmed.'.",
    )
    title_template = fields.Char(
        string="Title",
        required=True,
        default="Notification",
        help="Push notification title using Python format style.",
    )
    active = fields.Boolean(string="Active", default=True)

    _sql_constraints = [
        (
            "code_unique",
            "unique(code)",
            "The technical code of the mobile notification template must be unique.",
        )
    ]

    def _build_default_context(self, record):
        """Build a base context dict from the given record.

        This method can be overridden in inherited modules to provide
        richer context data per model.
        """
        ctx = {
            "record": record,
        }
        # Common fields that are safe to expose if they exist
        for field_name in (
            "name",
            "display_name",
        ):
            if hasattr(record, field_name):
                ctx[field_name] = getattr(record, field_name)
        return ctx

    def _render_text(self, template, context):
        """Render a text template using Python format style."""
        if not template:
            return ""
        try:
            return template.format(**context)
        except Exception as e:
            _logger.exception("Error rendering mobile notification template: %s", e)
            raise ValidationError(
                _(
                    "Failed to render mobile notification template.\n"
                    "Template: %(template)s\n"
                    "Error: %(error)s"
                )
                % {"template": template, "error": e}
            )

    def _render_body(self, record, extra_context=None):
        self.ensure_one()
        context = self._build_default_context(record)
        if extra_context:
            context.update(extra_context)
        return self._render_text(self.body_template, context)

    def _render_payload(self, record, target_member_ref, extra_context=None):
        """Build the final payload dict to be sent to external API."""
        self.ensure_one()
        context = self._build_default_context(record)
        context.update(
            {
                "member_ref": target_member_ref,
            }
        )
        if extra_context:
            context.update(extra_context)

        title = self._render_text(self.title_template, context)
        body = self._render_text(self.body_template, context)
        data_payload = {}
        if isinstance(context.get("data"), dict):
            data_payload = context.get("data")
        payload = {
            "membership_id": target_member_ref,
            "title": title,
            "body": body,
            "data": data_payload,
        }
        return payload

