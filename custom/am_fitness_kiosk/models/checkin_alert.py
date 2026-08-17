import re

from psycopg2.extras import Json

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


ALERT_CODES = frozenset({"O1", "O2", "O3", "O4", "O5", "O6", "R1"})

# The alert matrix intentionally uses flat summaries. Keeping this list narrow
# makes adding a stored detail an explicit privacy review decision.
APPROVED_SAFE_DETAIL_KEYS = frozenset(
    {
        "invoice_count",
        "has_overdue",
        "birthday_today",
        "package_name",
        "threshold_type",
        "usage_percent",
        "duration_percent",
        "remaining_units",
        "remaining_days",
        "remaining_percent",
        "effective_start",
        "effective_expiry",
        "locker_identifier",
        "first_use_type",
        "first_used_at",
        "reward_label",
        "reward_status",
        "reward_expiry",
        "class_name",
        "session_name",
        "class_start_at",
        "scan_at",
        "minutes_late",
        "branch_name",
    }
)

FORBIDDEN_NORMALIZED_KEY_PARTS = (
    "token",
    "digest",
    "birthdate",
    "dateofbirth",
    "vouchercode",
    "redemptioncode",
    "secret",
    "narration",
    "paymentreference",
    "bank",
    "accountdata",
    "accountnumber",
    "payload",
    "sessiondata",
    "sessioncookie",
    "membername",
    "membershipid",
    "email",
    "phone",
    "address",
)

# Stored summaries are deliberately selected from a reviewed catalogue.  Rule
# evaluators put variable facts in ``safe_details``; they must never interpolate
# member, invoice, voucher, token, or other source text into this free-text
# column.
APPROVED_STAFF_MESSAGES = {
    "O1": frozenset(
        {
            "Member has unpaid invoices.",
            "Member has multiple unpaid invoices.",
        }
    ),
    "O2": frozenset({"Member birthday today."}),
    "O3": frozenset({"Package usage reached its threshold."}),
    "O4": frozenset({"Locker access is nearing expiry."}),
    "O5": frozenset({"Member used their first qualifying package."}),
    "O6": frozenset({"Member has an unredeemed referral reward."}),
    "R1": frozenset({"Member arrived too late for the booked class."}),
}


class MemberCheckinAlert(models.Model):
    _name = "member.checkin.alert"
    _description = "Member Check-in Alert"
    _order = "evaluated_at desc, id desc"

    _sql_constraints = [
        (
            "member_checkin_alert_occurrence_unique",
            "unique(occurrence_key)",
            "This alert occurrence already exists.",
        ),
    ]

    checkin_id = fields.Many2one(
        "member.checkin",
        required=True,
        index=True,
        ondelete="cascade",
    )
    code = fields.Char(required=True, index=True)
    severity = fields.Selection(
        [("orange", "Orange"), ("red", "Red")], required=True
    )
    blocking = fields.Boolean(default=False)
    staff_message = fields.Text(required=True)
    source_model = fields.Char()
    source_res_id = fields.Integer()
    safe_details = fields.Json(default=dict)
    occurrence_key = fields.Char(required=True, index=True)
    condition_key = fields.Char(index=True)
    evaluated_at = fields.Datetime(required=True, default=fields.Datetime.now)
    acknowledged_by_id = fields.Many2one("res.users")
    acknowledged_at = fields.Datetime()

    @api.constrains(
        "checkin_id",
        "code",
        "severity",
        "blocking",
        "staff_message",
        "safe_details",
        "occurrence_key",
    )
    def _check_safe_alert_contract(self):
        for alert in self:
            if alert.code not in ALERT_CODES:
                raise ValidationError(_("This check-in alert code is not supported."))
            if alert.code == "R1":
                if alert.severity != "red" or not alert.blocking:
                    raise ValidationError(_("R1 alerts must be blocking Red alerts."))
            elif alert.severity != "orange" or alert.blocking:
                raise ValidationError(
                    _("Operational alerts must be non-blocking Orange alerts.")
                )
            expected_prefix = "checkin:%s:" % alert.checkin_id.id
            if not alert.occurrence_key.startswith(expected_prefix):
                raise ValidationError(
                    _("The alert occurrence must belong to its check-in.")
                )
            self._validate_occurrence_identity(
                alert.checkin_id,
                alert.code,
                alert.source_model,
                alert.source_res_id,
                alert.occurrence_key,
            )
            self._validate_staff_message(alert.code, alert.staff_message)
            self._validate_safe_details(alert.safe_details or {})

    @api.model
    def _normalize_detail_key(self, key):
        return re.sub(r"[^a-z0-9]", "", str(key).lower())

    @api.model
    def _validate_safe_details(self, details):
        if not isinstance(details, dict):
            raise ValidationError(_("Alert details must be a JSON object."))

        def validate(value):
            if isinstance(value, dict):
                for key, nested_value in value.items():
                    normalized = self._normalize_detail_key(key)
                    if any(
                        forbidden in normalized
                        for forbidden in FORBIDDEN_NORMALIZED_KEY_PARTS
                    ):
                        raise ValidationError(
                            _("Alert details contain a prohibited field.")
                        )
                    if key not in APPROVED_SAFE_DETAIL_KEYS:
                        raise ValidationError(
                            _("Alert details contain an unapproved field.")
                        )
                    validate(nested_value)
                return
            if isinstance(value, list):
                for item in value:
                    validate(item)
                return
            if value is not None and not isinstance(value, (bool, int, float, str)):
                raise ValidationError(
                    _("Alert details contain an unsupported JSON value.")
                )

        validate(details)
        return True

    @api.model
    def _validate_staff_message(self, code, message):
        if message not in APPROVED_STAFF_MESSAGES.get(code, ()):
            raise ValidationError(
                _("Alert summaries must use a reviewed privacy-safe message.")
            )
        return True

    @api.model
    def _validate_occurrence_identity(
        self, checkin, code, source_model, source_res_id, occurrence_key
    ):
        expected_prefix = "checkin:%s:%s:" % (checkin.id, code)
        if not occurrence_key or not occurrence_key.startswith(expected_prefix):
            raise ValidationError(
                _("The alert occurrence does not match its check-in and rule.")
            )
        has_source_model = bool(source_model)
        has_source_id = bool(source_res_id)
        if has_source_model != has_source_id:
            raise ValidationError(
                _("An alert occurrence source requires both model and record.")
            )
        if has_source_model:
            expected = "%s%s:%s" % (
                expected_prefix,
                source_model,
                source_res_id,
            )
            if occurrence_key != expected:
                raise ValidationError(
                    _("The alert occurrence does not match its source record.")
                )
        elif not occurrence_key[len(expected_prefix) :]:
            raise ValidationError(_("The alert occurrence scope is required."))
        return True

    @api.model
    def _prepare_result_values(self, checkin, result):
        checkin = checkin.exists().ensure_one()
        if not isinstance(result, dict):
            raise ValidationError(_("An alert evaluator must return an object."))
        permitted = {
            "code",
            "severity",
            "blocking",
            "staff_message",
            "source_model",
            "source_res_id",
            "safe_details",
            "occurrence_key",
            "condition_key",
            "evaluated_at",
        }
        unexpected = set(result) - permitted
        if unexpected:
            raise ValidationError(_("An alert evaluator returned unsupported data."))
        vals = {key: result.get(key) for key in permitted if key in result}
        vals["checkin_id"] = checkin.id
        vals.setdefault("severity", "orange")
        vals.setdefault("blocking", False)
        vals.setdefault("safe_details", {})
        vals.setdefault("evaluated_at", fields.Datetime.now())
        vals["source_model"] = vals.get("source_model") or None
        vals["source_res_id"] = vals.get("source_res_id") or None
        for required in ("code", "staff_message", "occurrence_key"):
            if not vals.get(required):
                raise ValidationError(_("An alert evaluator omitted required data."))
        self._validate_safe_details(vals["safe_details"])
        code = vals["code"]
        if code not in ALERT_CODES:
            raise ValidationError(_("This check-in alert code is not supported."))
        if code == "R1":
            if vals["severity"] != "red" or not vals["blocking"]:
                raise ValidationError(_("R1 alerts must be blocking Red alerts."))
        elif vals["severity"] != "orange" or vals["blocking"]:
            raise ValidationError(
                _("Operational alerts must be non-blocking Orange alerts.")
            )
        self._validate_staff_message(code, vals["staff_message"])
        self._validate_occurrence_identity(
            checkin,
            code,
            vals.get("source_model"),
            vals.get("source_res_id"),
            vals["occurrence_key"],
        )
        return vals

    @api.model
    def _upsert_result(self, checkin, result):
        """Persist one occurrence while preserving acknowledgement audit data."""
        vals = self._prepare_result_values(checkin, result)
        occurrence_key = vals["occurrence_key"]
        self.env.cr.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            ["member.checkin.alert:%s" % occurrence_key],
        )
        # Raw UPSERT is deliberate: under Odoo's REPEATABLE READ isolation a
        # contender whose snapshot predates the winner receives PostgreSQL's
        # native SQLSTATE 40001. The RPC transaction retry then re-enters with
        # a fresh snapshot instead of attempting an unsound same-snapshot read.
        self.check_access_rights("create")
        self.check_access_rights("write")
        with self.env.cr.savepoint():
            self.env.cr.execute(
                """
                INSERT INTO member_checkin_alert (
                    checkin_id, code, severity, blocking, staff_message,
                    source_model, source_res_id, safe_details,
                    occurrence_key, condition_key, evaluated_at,
                    create_uid, create_date, write_uid, write_date
                ) VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s,
                    %s, NOW(), %s, NOW()
                )
                ON CONFLICT (occurrence_key) DO UPDATE SET
                    severity = EXCLUDED.severity,
                    blocking = EXCLUDED.blocking,
                    staff_message = EXCLUDED.staff_message,
                    source_model = EXCLUDED.source_model,
                    source_res_id = EXCLUDED.source_res_id,
                    safe_details = EXCLUDED.safe_details,
                    condition_key = EXCLUDED.condition_key,
                    evaluated_at = EXCLUDED.evaluated_at,
                    write_uid = EXCLUDED.write_uid,
                    write_date = NOW()
                WHERE member_checkin_alert.checkin_id = EXCLUDED.checkin_id
                  AND member_checkin_alert.code = EXCLUDED.code
                RETURNING id
                """,
                [
                    vals["checkin_id"],
                    vals["code"],
                    vals["severity"],
                    vals["blocking"],
                    vals["staff_message"],
                    vals.get("source_model"),
                    vals.get("source_res_id"),
                    Json(vals["safe_details"]),
                    occurrence_key,
                    vals.get("condition_key"),
                    vals["evaluated_at"],
                    self.env.uid,
                    self.env.uid,
                ],
            )
            row = self.env.cr.fetchone()
        if not row:
            raise ValidationError(
                _("This alert occurrence belongs to another check-in or rule.")
            )
        alert = self.browse(row[0])
        alert.invalidate_recordset()
        return alert

    def unlink(self):
        raise AccessError(_("Check-in alerts are permanent audit records."))


class MemberCheckin(models.Model):
    _inherit = "member.checkin"

    alert_ids = fields.One2many(
        "member.checkin.alert", "checkin_id", string="Alerts", readonly=True
    )
