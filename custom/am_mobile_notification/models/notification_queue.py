from odoo import api, fields, models, _
from odoo.exceptions import UserError

import json
import logging
from datetime import timedelta
import requests

_logger = logging.getLogger(__name__)


class MobileNotificationQueue(models.Model):
    _name = "am.mobile.notification.queue"
    _description = "Mobile Notification Queue"
    _order = "create_date desc"

    name = fields.Char(string="Name", compute="_compute_name", store=True)
    template_id = fields.Many2one(
        "am.mobile.notification.template",
        string="Template",
        required=True,
     
    )
    res_model = fields.Char(string="Related Document Model", required=True)
    res_id = fields.Integer(string="Related Document ID", required=True)
    res_ref = fields.Reference(
        string="Related Document",
        selection=lambda self: self._referenceable_models(),
        compute="_compute_res_ref",
        store=False,
    )
    target_member_ref = fields.Char(
        string="Target Member Reference",
        required=True,
        help="Identifier used by the mobile app to identify the recipient "
        "(e.g. membership ID).",
    )
    payload = fields.Text(
        string="Payload (JSON)",
        help="Final JSON payload that will be sent to the external API.",
    )
    state = fields.Selection(
        [
            ("pending", "Pending"),
            ("sending", "Sending"),
            ("done", "Done"),
            ("error", "Error"),
            ("cancelled", "Cancelled"),
        ],
        string="Status",
        default="pending",
        index=True,
    )
    last_error = fields.Text(string="Last Error")
    attempt_count = fields.Integer(string="Attempt Count", default=0)
    max_attempts = fields.Integer(string="Max Attempts", default=3)
    next_attempt_at = fields.Datetime(
        string="Next Attempt At",
        help="Do not retry before this time.",
    )
    sent_at = fields.Datetime(string="Sent At")
    http_status_code = fields.Char(string="HTTP Status Code")
    http_response = fields.Text(string="HTTP Response Body")
    config_id = fields.Many2one(
        "am.mobile.notification.config",
        string="Configuration Used",
       
    )

    @api.depends("template_id", "res_model", "res_id", "target_member_ref")
    def _compute_name(self):
        for rec in self:
            parts = []
            if rec.template_id:
                parts.append(rec.template_id.name or rec.template_id.code)
            if rec.target_member_ref:
                parts.append("[%s]" % rec.target_member_ref)
            if rec.res_model and rec.res_id:
                parts.append("%s,%s" % (rec.res_model, rec.res_id))
            rec.name = " - ".join(parts) if parts else _("Notification Queue Item")

    @api.depends("res_model", "res_id")
    def _compute_res_ref(self):
        for rec in self:
            if rec.res_model and rec.res_id:
                rec.res_ref = "%s,%s" % (rec.res_model, rec.res_id)
            else:
                rec.res_ref = False

    @api.model
    def _referenceable_models(self):
        # Allow reference to all models; Odoo will filter invalid ones gracefully.
        models = self.env["ir.model"].sudo().search([])
        return [(m.model, m.name) for m in models]

    @api.model
    def enqueue_from_template(
        self,
        template_code,
        record,
        target_member_ref,
        extra_context=None,
        max_attempts=3,
    ):
        """Public API to enqueue a notification from business logic.

        :param template_code: Technical code of the template to use.
        :param record: Recordset (single record) used to render the template.
        :param target_member_ref: Identifier in the mobile app (membership ID, etc.).
        :param extra_context: Optional extra context dict for template rendering.
        :param max_attempts: Maximum retry attempts.
        """
        if not record or len(record) != 1:
            raise UserError(_("enqueue_from_template expects a single record."))

        template = (
            self.env["am.mobile.notification.template"]
            .sudo()
            .search(
                [
                    ("code", "=", template_code),
                    ("active", "=", True),
                ],
                limit=1,
            )
        )
        if not template:
            raise UserError(
                _(
                    "No active mobile notification template found for code '%(code)s'."
                )
                % {"code": template_code}
            )

        payload_dict = template._render_payload(
            record, target_member_ref=target_member_ref, extra_context=extra_context
        )

        values = {
            "template_id": template.id,
            "res_model": record._name,
            "res_id": record.id,
            "target_member_ref": target_member_ref,
            "payload": json.dumps(payload_dict),
            "state": "pending",
            "attempt_count": 0,
            "max_attempts": max_attempts,
        }
        queue_item = self.sudo().create(values)
        _logger.info(
            "Enqueued mobile notification (template=%s, res=%s,%s, member_ref=%s)",
            template.code,
            record._name,
            record.id,
            target_member_ref,
        )
        return queue_item

    @api.model
    def enqueue_class_template(self, template_code, booking, extra_context=None, max_attempts=3):
        """Helper to enqueue class-related notifications from class.booking."""
        if not booking or len(booking) != 1:
            raise UserError(_("enqueue_class_template expects a single class booking record."))
        member_ref = booking.partner_id.membership
        if not member_ref:
            return False

        schedule = booking.class_schedule_id
        start_dt = schedule.start_datetime if schedule else False
        extra = {
            'class_name': schedule.class_id.name if schedule and schedule.class_id else '',
            'branch_name': schedule.company_id.name if schedule and schedule.company_id else '',
            'start_time': fields.Datetime.context_timestamp(booking, start_dt).strftime('%I:%M%p').lower().lstrip('0') if start_dt else '',
            'date': fields.Datetime.context_timestamp(booking, start_dt).strftime('%d %b %Y') if start_dt else '',
            'instructor_name': schedule.instructor_name if schedule else '',
            'replacement_instructor_name': schedule.replacement_instructor_id.name if schedule and schedule.replacement_instructor_id else '',
            'available_slots': max(schedule.available, 0) if schedule else 0,
            'old_class_name': '',
            'new_class_name': '',
            'data': {
                'deep_link': '/bookings/upcoming',
                'booking_id': booking.id,
                'class_schedule_id': schedule.id if schedule else False,
            },
        }
        if extra_context:
            extra.update(extra_context)
        return self.enqueue_from_template(
            template_code=template_code,
            record=booking,
            target_member_ref=member_ref,
            extra_context=extra,
            max_attempts=max_attempts,
        )

    @api.model
    def enqueue_from_xmlid(
        self,
        xmlid,
        record,
        target_member_ref,
        extra_context=None,
        max_attempts=3,
    ):
        """Public API to enqueue a notification by XML ID.

        :param xmlid: XML ID of the template (e.g. 'am_mobile_notification.noti_class_booking_confirmed').
        :param record: Recordset (single record) used to render the template.
        :param target_member_ref: Identifier in the mobile app (membership ID, etc.).
        :param extra_context: Optional extra context dict for template rendering.
        :param max_attempts: Maximum retry attempts.
        """
        if not record or len(record) != 1:
            raise UserError(_("enqueue_from_xmlid expects a single record."))

        try:
            template = self.env.ref(xmlid)
        except ValueError:
            raise UserError(_("Notification template with XML ID '%s' not found.") % xmlid)

        if not isinstance(template, self.env["am.mobile.notification.template"]):
            raise UserError(
                _("XML ID '%s' does not refer to a mobile notification template.") % xmlid
            )

        if not template.active:
            raise UserError(_("Notification template '%s' is inactive.") % (template.name,))

        payload_dict = template._render_payload(
            record, target_member_ref=target_member_ref, extra_context=extra_context
        )

        values = {
            "template_id": template.id,
            "res_model": record._name,
            "res_id": record.id,
            "target_member_ref": target_member_ref,
            "payload": json.dumps(payload_dict),
            "state": "pending",
            "attempt_count": 0,
            "max_attempts": max_attempts,
        }
        queue_item = self.sudo().create(values)
        _logger.info(
            "Enqueued mobile notification via XML ID (xmlid=%s, template=%s, res=%s,%s, member_ref=%s)",
            xmlid,
            template.code,
            record._name,
            record.id,
            target_member_ref,
        )
        return queue_item

    @api.model
    def _cron_send_pending_notifications(self, limit=50):
        """Cron job to send pending/error notifications."""
        now = fields.Datetime.now()
        domain = [
            ("state", "in", ("pending", "error")),
            "|",
            ("next_attempt_at", "=", False),
            ("next_attempt_at", "<=", now),
        ]
        queue_items = self.search(domain, limit=limit)
        for item in queue_items:
            try:
                if item.attempt_count >= item.max_attempts:
                    item.sudo().write(
                        {
                            "state": "error",
                            "last_error": _(
                                "Maximum number of attempts reached for this notification."
                            ),
                            "next_attempt_at": False,
                        }
                    )
                else:
                    item._send_one()
            except Exception as e:
                _logger.exception("Unexpected error while sending notification: %s", e)

    def _get_backoff_delay(self):
        """Return a timedelta for the next retry based on attempt_count."""
        # Exponential backoff: 2, 4, 8, 16 minutes...
        minutes = 2 * (2 ** max(self.attempt_count - 1, 0))
        return timedelta(minutes=minutes)

    def action_force_send(self):
        """Force immediate send from UI, bypassing next_attempt_at gating."""
        for rec in self:
            if rec.state == "cancelled":
                continue
            rec.sudo().write(
                {
                    "next_attempt_at": False,
                    "last_error": False,
                }
            )
            rec._send_one()
        return True

    def _send_one(self):
        """Send this notification to the external API."""
        self.ensure_one()
        if self.state in ("done", "cancelled"):
            return

        Config = self.env["am.mobile.notification.config"].sudo()
        config = Config.get_active_config()

        try:
            payload = json.loads(self.payload or "{}")
        except Exception:
            payload = {}

        headers = {"Content-Type": "application/json"}

        if config.api_auth_type == "header_token" and config.api_auth_token:
            prefix = (config.api_auth_prefix or "Bearer").strip()
            headers["Authorization"] = "%s %s" % (prefix, config.api_auth_token)

        auth = None
        if config.api_auth_type == "basic":
            auth = (config.api_basic_user or "", config.api_basic_password or "")

        url = self.env["ir.config_parameter"].sudo().amore_mobile_apps_url(config.api_base_url)

        self.sudo().write(
            {
                "state": "sending",
                "config_id": config.id,
                "attempt_count": self.attempt_count + 1,
                "last_error": False,
            }
        )

        try:
            response = requests.post(
                url,
                json=payload,
                headers=headers,
                timeout=config.api_timeout or 10,
                auth=auth,
            )
            self._handle_response(response)
        except Exception as e:
            _logger.exception("Error sending mobile notification: %s", e)
            delay = self._get_backoff_delay()
            next_attempt = fields.Datetime.now() + delay
            self.sudo().write(
                {
                    "state": "error",
                    "last_error": str(e),
                    "next_attempt_at": next_attempt,
                }
            )

    def _handle_response(self, response):
        self.ensure_one()
        text = ""
        try:
            text = response.text
        except Exception:
            text = ""

        vals = {
            "http_status_code": str(response.status_code),
            "http_response": text[:2000],
        }

        if 200 <= response.status_code < 300:
            vals.update(
                {
                    "state": "done",
                    "sent_at": fields.Datetime.now(),
                    "next_attempt_at": False,
                    "last_error": False,
                }
            )
            _logger.info(
                "Mobile notification sent successfully (queue id=%s, status=%s)",
                self.id,
                response.status_code,
            )
        else:
            delay = self._get_backoff_delay()
            next_attempt = fields.Datetime.now() + delay
            vals.update(
                {
                    "state": "error",
                    "last_error": _(
                        "HTTP error %(code)s when calling mobile notification API."
                    )
                    % {"code": response.status_code},
                    "next_attempt_at": next_attempt,
                }
            )
            _logger.warning(
                "Failed to send mobile notification (queue id=%s, status=%s)",
                self.id,
                response.status_code,
            )

        self.sudo().write(vals)
