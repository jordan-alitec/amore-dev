# -*- coding: utf-8 -*-
from datetime import timedelta

import pytz
from psycopg2 import IntegrityError

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .res_partner import TIME_BLOCK_BUFFER_MINUTES, TIME_BLOCK_RANGE_HOURS


class MemberCheckin(models.Model):
    _inherit = "member.checkin"

    _MANUAL_RESULT_CODES = {
        "class": "CLASS_CHECKIN_SUCCESS",
        "gym": "GYM_CHECKIN_SUCCESS",
        "pt": "PT_CHECKIN_SUCCESS",
        "wellness": "LEGACY_SUCCESS",
    }

    @api.model
    def _resolve_member_branch(self, member):
        """Resolve a loaded compatibility caller to one explicit branch."""
        member = member.exists().ensure_one()
        registry = member.home_branch_code or member.branch_code
        branch = self.env.company
        if registry and branch.company_registry != registry:
            branch = self.env["res.company"].search(
                [("company_registry", "=", registry)], limit=1
            )
        if not branch:
            raise ValidationError(_("The member branch is not available."))
        member._ensure_kiosk_partner_company(branch)
        return branch

    @api.model
    def _record_manual_terminal(
        self, member, branch, checkin_type, effect_callback, scan_at=None
    ):
        """Run one staff-only effect behind the canonical terminal lifecycle."""
        member = member.exists().ensure_one()
        branch = branch.exists().ensure_one()
        if checkin_type not in self._MANUAL_RESULT_CODES:
            raise ValidationError(_("This manual check-in type is not supported."))
        if not callable(effect_callback):
            raise ValidationError(_("A manual check-in effect is required."))
        member._ensure_kiosk_partner_company(branch)
        scan_at = self._normalize_scan_at(scan_at)
        context = {
            "allowed_company_ids": [branch.id],
            "am_fitness_kiosk_company_id": branch.id,
            "am_fitness_kiosk_company_registry": branch.company_registry,
        }
        terminal = self.with_company(branch).with_context(**context)
        checkin = terminal.create(
            {
                "partner_id": member.id,
                "company_id": branch.id,
                "checkin_time": scan_at,
                "first_scan_at": scan_at,
                "business_date": terminal._get_branch_business_date(
                    branch, scan_at
                ),
            }
        )
        checkin._run_orange_alert_phase("pre_effect")
        try:
            with self.env.cr.savepoint():
                effect_values = effect_callback(checkin, scan_at) or {}
                if not isinstance(effect_values, dict):
                    raise ValidationError(
                        _("A manual check-in effect returned invalid data.")
                    )
                allowed_values = {
                    "class_booking_ids",
                    "service_booking_id",
                    "trainer_booking_ids",
                    "package_usage_ids",
                    "gym_entry_log_id",
                }
                if set(effect_values) - allowed_values:
                    raise ValidationError(
                        _("A manual check-in effect returned unsupported data.")
                    )
        except (UserError, ValidationError):
            checkin._transition(
                {"pending"},
                "failed",
                expected_version=checkin.version,
                values={
                    "checkin_type": checkin_type,
                    "result_code": self.RESULT_DOMAIN_ERROR,
                    "remarks": _("Check-in is not allowed."),
                    "completed_at": fields.Datetime.now(),
                },
            )
            return checkin

        values = dict(effect_values)
        values.update(
            {
                "checkin_type": checkin_type,
                "result_code": self._MANUAL_RESULT_CODES[checkin_type],
                "completed_at": fields.Datetime.now(),
            }
        )
        checkin._transition(
            {"pending"},
            "success",
            expected_version=checkin.version,
            values=values,
        )
        return checkin

    @api.model
    def submit_kiosk_scan(self, member, branch, request_id=None, scan_at=None):
        """Run the existing kiosk check-in flow through one orchestration point."""
        member = member.exists().ensure_one()
        branch = branch.exists().ensure_one()
        scan_at = self._normalize_scan_at(scan_at)
        request_id = request_id.strip() if request_id else None

        member._ensure_kiosk_partner_company(branch)
        kiosk_context = {
            "allowed_company_ids": [branch.id],
            "am_fitness_kiosk_company_id": branch.id,
            "am_fitness_kiosk_company_registry": branch.company_registry,
        }
        orchestrator = self.with_company(branch).with_context(**kiosk_context)
        member = member.with_company(branch).with_context(**kiosk_context)

        if request_id:
            orchestrator._lock_checkin_request(request_id)
            existing = orchestrator._resolve_existing_checkin_request(
                request_id, member, branch
            )
            if existing:
                return orchestrator._project_existing_checkin_request(
                    existing, member, branch
                )

            orchestrator._lock_allow_gym_member_branch(member, branch)
            allow_gym_checkin = orchestrator._find_active_allow_gym(
                member, branch, scan_at
            )
            if allow_gym_checkin:
                with self.env.cr.savepoint():
                    return allow_gym_checkin._process_allow_gym_rescan(
                        request_id, scan_at
                    )
            if orchestrator.env.context.get(
                "_am_fitness_kiosk_serialization_retry"
            ):
                recovered = orchestrator._recover_allow_gym_retry_terminal(
                    member,
                    branch,
                    request_id,
                    orchestrator.env.context.get(
                        "_am_fitness_kiosk_retry_marker"
                    ),
                )
                if recovered:
                    return recovered._kiosk_safe_projection()

        context = orchestrator._resolve_checkin_context(member, branch, scan_at)
        r1_booking = context["earliest_pending_class_booking"]
        is_r1_late = bool(
            r1_booking and orchestrator._is_r1_late(r1_booking, scan_at)
        )
        checkin_vals = {
            "partner_id": member.id,
            "checkin_time": scan_at,
            "first_scan_at": scan_at,
            "company_id": branch.id,
            "business_date": orchestrator._get_branch_business_date(
                branch, scan_at
            ),
        }
        if request_id:
            checkin_vals["request_id"] = request_id
        if context["gym_package"] and not is_r1_late:
            checkin_vals["service_package_id"] = context["gym_package"].id
        try:
            with self.env.cr.savepoint():
                checkin = orchestrator._create_lifecycle_records(checkin_vals)
        except IntegrityError:
            self.env.clear()
            winner_projection = orchestrator._recover_winning_checkin_request(
                request_id, member, branch
            )
            if winner_projection is None:
                raise
            return winner_projection
        checkin._run_orange_alert_phase("pre_effect")
        if is_r1_late:
            return orchestrator._persist_r1_block(checkin, r1_booking)
        try:
            with self.env.cr.savepoint():
                effect_result = orchestrator._run_canonical_effects(
                    checkin, context, scan_at
                )
        except (UserError, ValidationError):
            return orchestrator._persist_expected_failure(checkin, context)

        processed_classes = effect_result["processed_classes"]
        processed_trainers = effect_result["processed_trainers"]
        package_usages = effect_result["package_usages"]
        gym_entry_log = effect_result["gym_entry_log"]
        checkin_type, result_code = orchestrator._result_contract(context)

        checkin.with_context(
            am_fitness_kiosk_o3_effect_package_ids=effect_result[
                "service_packages"
            ].ids
        )._run_orange_alert_phase("post_effect")

        link_vals = {
            "checkin_type": checkin_type,
            "result_code": result_code,
            "completed_at": fields.Datetime.now(),
        }
        if processed_classes:
            link_vals["class_booking_ids"] = [
                (6, 0, [booking.id for booking, _processed in processed_classes])
            ]
        if processed_trainers:
            link_vals["trainer_booking_ids"] = [
                (6, 0, [booking.id for booking, _processed in processed_trainers])
            ]
        if package_usages:
            link_vals["package_usage_ids"] = [(6, 0, package_usages.ids)]
        if gym_entry_log:
            link_vals["gym_entry_log_id"] = gym_entry_log.id

        checkin._transition(
            {"pending"},
            "success",
            expected_version=checkin.version,
            values=link_vals,
        )

        return checkin._kiosk_safe_projection()

    @api.model
    def _lock_checkin_request(self, request_id):
        """Serialize request/rescan UUID lookup across both storage fields."""
        self.env.cr.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            [request_id],
        )

    @api.model
    def _resolve_existing_checkin_request(self, request_id, member, branch):
        if not request_id:
            return self.env["member.checkin"]
        existing = self.search(
            [
                "|",
                ("request_id", "=", request_id),
                ("rescan_request_id", "=", request_id),
            ],
            limit=1,
        )
        if existing:
            return existing
        self.env.cr.execute(
            """
            SELECT id
              FROM member_checkin
             WHERE rescan_request_aliases @> jsonb_build_array(%s::text)
             ORDER BY id
             LIMIT 1
            """,
            [request_id],
        )
        row = self.env.cr.fetchone()
        return self.browse(row[0]) if row else self.browse()

    @api.model
    def _lock_allow_gym_member_branch(self, member, branch):
        self.env.cr.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            ["member.checkin.allow_gym:%s:%s" % (member.id, branch.id)],
        )

    @api.model
    def _load_winning_checkin_request(self, request_id):
        """Reload a committed unique-index winner after savepoint rollback."""
        self.env.cr.execute(
            """
            SELECT id
              FROM member_checkin
             WHERE request_id = %s OR rescan_request_id = %s
             ORDER BY id
             LIMIT 1
            """,
            [request_id, request_id],
        )
        row = self.env.cr.fetchone()
        return self.browse(row[0]) if row else self.browse()

    @api.model
    def _recover_winning_checkin_request(self, request_id, member, branch):
        """Project a concurrent winner from a fresh committed-data snapshot."""
        with self.pool.cursor() as cursor:
            env = api.Environment(cursor, self.env.uid, dict(self.env.context))
            model = env[self._name]
            winner = model._load_winning_checkin_request(request_id)
            if not winner:
                return None
            return model._project_existing_checkin_request(
                winner,
                env["res.partner"].browse(member.id),
                env["res.company"].browse(branch.id),
            )

    @api.model
    def _project_existing_checkin_request(self, checkin, member, branch):
        if checkin.partner_id != member or checkin.company_id != branch:
            return self._rejected_request_projection()
        return checkin._kiosk_safe_projection()

    @api.model
    def _find_active_allow_gym(self, member, branch, scan_at):
        """Lock the current grant, expiring it in place when it is overdue.

        The row is selected before locking so a scan already contending with a
        consumption never falls through into a second initial check-in after
        the winning transaction changes the row's state.
        """
        candidate = self.search(
            [
                ("partner_id", "=", member.id),
                ("company_id", "=", branch.id),
                ("state", "=", "waiting_rescan"),
                ("allow_gym_state", "=", "granted"),
                ("origin_block_code", "=", self.RESULT_R1_CLASS_LATE),
            ],
            order="allow_gym_granted_at desc, id desc",
            limit=1,
        )
        if not candidate:
            return candidate

        retry_marker = self.env.context.get(
            "_am_fitness_kiosk_retry_marker"
        )
        if isinstance(retry_marker, dict):
            retry_marker["candidate_checkin_id"] = candidate.id

        candidate._lock_for_update()
        candidate.invalidate_recordset()
        if not (
            candidate.partner_id == member
            and candidate.company_id == branch
            and candidate.state == "waiting_rescan"
            and candidate.allow_gym_state == "granted"
            and candidate.origin_block_code == self.RESULT_R1_CLASS_LATE
        ):
            return candidate

        return candidate

    @api.model
    def _recover_allow_gym_retry_terminal(
        self, member, branch, request_id, retry_marker
    ):
        """Bind an Odoo serialization retry to its just-completed grant."""
        if not isinstance(retry_marker, dict):
            return self.browse()
        candidate_id = retry_marker.get("candidate_checkin_id")
        candidate = (
            self.browse(candidate_id).exists()
            if candidate_id
            else self.browse()
        )
        if not candidate:
            return candidate
        candidate._lock_for_update()
        candidate.invalidate_recordset()
        if not (
            candidate.partner_id == member
            and candidate.company_id == branch
            and candidate.origin_block_code == self.RESULT_R1_CLASS_LATE
            and candidate.state in {"success", "failed", "blocked"}
            and candidate.allow_gym_state in {"consumed", "cancelled", "expired"}
        ):
            return self.browse()
        aliases = list(candidate.rescan_request_aliases or [])
        if request_id != candidate.rescan_request_id and request_id not in aliases:
            aliases.append(request_id)
            candidate._write_lifecycle_values({"rescan_request_aliases": aliases})
        return candidate

    def _process_allow_gym_rescan(self, request_id, scan_at):
        """Consume a granted R1 gym permission after one physical rescan."""
        self.ensure_one()
        self._lock_for_update()
        self.invalidate_recordset()
        if not (
            self.state == "waiting_rescan"
            and self.allow_gym_state == "granted"
            and self.result_code == self.RESULT_R1_CLASS_LATE
            and self.origin_block_code == self.RESULT_R1_CLASS_LATE
        ):
            return self._kiosk_safe_projection()

        self._write_lifecycle_values(
            {
                "rescan_request_id": request_id,
                "rescan_at": scan_at,
            }
        )
        if self._expire_locked_allow_gym_if_due(scan_at, self.version):
            self.invalidate_recordset()
            return self._kiosk_safe_projection()
        self._run_orange_alert_phase("pre_effect")
        package = self.env["service.package"]._get_usable_gym_package(
            self.partner_id, self.company_id, scan_at
        )
        if not package:
            return self._persist_allow_gym_rescan_failure(
                self.RESULT_PACKAGE_NOT_ELIGIBLE_FOR_BRANCH
            )

        package_usage_states_before = self._snapshot_package_usage_states(
            self.partner_id, service_package=package
        )
        try:
            with self.env.cr.savepoint():
                gym_entry_log = self._perform_gym_effect(
                    package, scan_at=scan_at
                )
                if not gym_entry_log:
                    raise UserError(_("Check-in is not allowed."))
        except (UserError, ValidationError):
            return self._persist_allow_gym_rescan_failure(
                self.RESULT_CHECKIN_NOT_ALLOWED
            )

        effect_package_usages = self._package_usages_changed_since(
            self.partner_id,
            package_usage_states_before,
            service_package=package,
        )
        self.with_context(
            am_fitness_kiosk_o3_effect_package_ids=effect_package_usages.mapped(
                "service_package_id"
            ).ids
        )._run_orange_alert_phase("post_effect")
        completed_at = fields.Datetime.now()
        self._transition(
            {"waiting_rescan"},
            "success",
            expected_version=self.version,
            values={
                "checkin_type": "gym",
                "result_code": self.RESULT_GYM_SUCCESS,
                "origin_block_code": self.RESULT_R1_CLASS_LATE,
                "allow_gym_state": "consumed",
                "allow_gym_consumed_at": completed_at,
                "service_package_id": package.id,
                "gym_entry_log_id": gym_entry_log.id,
                "package_usage_ids": [(6, 0, effect_package_usages.ids)],
                "completed_at": completed_at,
                "remarks": _(
                    "Gym access completed after the authorized physical rescan."
                ),
            },
        )
        return self._kiosk_safe_projection()

    def _persist_allow_gym_rescan_failure(self, result_code):
        self.ensure_one()
        self._transition(
            {"waiting_rescan"},
            "failed",
            expected_version=self.version,
            values={
                "checkin_type": "gym",
                "result_code": result_code,
                "origin_block_code": self.RESULT_R1_CLASS_LATE,
                "allow_gym_state": "cancelled",
                "allow_gym_cancelled_at": self.rescan_at,
                "remarks": _("Gym access is not available for this rescan."),
            },
        )
        return self._kiosk_safe_projection()

    @api.model
    def _rejected_request_projection(self):
        if self.env.context.get("_am_fitness_kiosk_legacy_response"):
            return {
                "success": False,
                "error": _("This kiosk request cannot be replayed."),
                "result": None,
            }
        return {
            "checkin_id": False,
            "status": "rejected",
            "message": _("This kiosk request cannot be replayed."),
        }

    def _kiosk_safe_projection(self):
        self.ensure_one()
        is_r1_block = (
            self.state == "blocked"
            and self.result_code == self.RESULT_R1_CLASS_LATE
        )
        if not self.env.context.get("_am_fitness_kiosk_legacy_response"):
            if is_r1_block:
                message = _("Please contact the front desk for assistance.")
            elif self.state == "success":
                message = _("Check-in successful.")
            else:
                message = _("Check-in is not allowed.")
            return self._safe_response(self, message)

        if self.state != "success":
            if is_r1_block:
                error = _("Please contact the front desk for assistance.")
            elif (
                self.state == "failed"
                and self.checkin_type == "gym"
                and self.result_code == self.RESULT_CHECKIN_NOT_ALLOWED
                and not self.service_package_id
            ):
                error = _("No valid gym package available")
            else:
                error = _("Check-in is not allowed.")
            return {"success": False, "error": error, "result": None}

        context = self._resolve_checkin_context(
            self.partner_id, self.company_id, self.checkin_time
        )
        return self.partner_id._build_checkin_response(
            [(booking, False) for booking in self.class_booking_ids],
            [(booking, False) for booking in self.trainer_booking_ids],
            self.gym_entry_log_id,
            context["window_start"],
            context["window_end"],
            context["partner_tz"],
        )

    @api.model
    def _run_canonical_effects(self, checkin, context, scan_at):
        """Run canonical effects; the caller owns the database savepoint."""
        member = checkin.partner_id
        package_usage_states_before = self._snapshot_package_usage_states(member)

        package_usages = self.env["package.usage"]
        processed_classes = []
        processed_trainers = []
        gym_entry_log = False

        if context["eligible_class_bookings"] or context["eligible_trainer_bookings"]:
            for booking in context["eligible_class_bookings"]:
                requires_effect = booking.state == "booked"
                processed = checkin._perform_class_effect(booking)
                if requires_effect and processed is not True:
                    raise UserError(_("Check-in is not allowed."))
                processed_classes.append((booking, processed))

            for booking in context["eligible_trainer_bookings"]:
                requires_effect = booking.state == "book"
                (
                    processed,
                    pt_package_usage,
                    booking_gym_entry,
                    fitness_package_usage,
                ) = member._process_trainer_booking_checkin_with_gym(
                    booking, checkin, scan_at
                )
                if requires_effect and not processed:
                    raise UserError(_("Check-in is not allowed."))
                processed_trainers.append((booking, processed))
                if pt_package_usage:
                    package_usages |= pt_package_usage
                if fitness_package_usage:
                    package_usages |= fitness_package_usage
                gym_entry_log = booking_gym_entry or gym_entry_log
        else:
            gym_entry_log = checkin._perform_gym_effect(context["gym_package"])
            if not gym_entry_log:
                raise UserError(_("Check-in is not allowed."))

        changed_package_usages = self._package_usages_changed_since(
            member, package_usage_states_before
        )
        effect_candidates = package_usages
        for booking, processed in processed_classes:
            if processed is True and booking.package_usage_id:
                effect_candidates |= booking.package_usage_id
        if not (
            context["eligible_class_bookings"]
            or context["eligible_trainer_bookings"]
        ):
            effect_candidates |= changed_package_usages.filtered(
                lambda usage: usage.service_package_id == context["gym_package"]
            )
        effect_package_usages = changed_package_usages & effect_candidates
        return {
            "processed_classes": processed_classes,
            "processed_trainers": processed_trainers,
            "package_usages": package_usages,
            "gym_entry_log": gym_entry_log,
            "service_packages": effect_package_usages.mapped(
                "service_package_id"
            ),
        }

    @api.model
    def _snapshot_package_usage_states(self, member, service_package=False):
        domain = [("partner_id", "=", member.id)]
        if service_package:
            domain.append(("service_package_id", "=", service_package.id))
        return {
            usage.id: usage.state
            for usage in self.env["package.usage"].search(domain)
        }

    @api.model
    def _package_usages_changed_since(
        self, member, states_before, service_package=False
    ):
        domain = [("partner_id", "=", member.id)]
        if service_package:
            domain.append(("service_package_id", "=", service_package.id))
        usages = self.env["package.usage"].search(domain)
        return usages.filtered(
            lambda usage: usage.id not in states_before
            or states_before[usage.id] != usage.state
        )

    @api.model
    def _normalize_scan_at(self, scan_at):
        scan_at = fields.Datetime.to_datetime(scan_at) or fields.Datetime.now()
        if scan_at.tzinfo is not None:
            scan_at = scan_at.astimezone(pytz.UTC).replace(tzinfo=None)
        return scan_at

    @api.model
    def _get_branch_business_date(self, branch, scan_at):
        branch_tz = pytz.timezone(branch.partner_id.tz or "UTC")
        scan_utc = pytz.UTC.localize(scan_at)
        return scan_utc.astimezone(branch_tz).date()

    @api.model
    def _result_contract(self, context):
        if context["eligible_class_bookings"]:
            return "class", self.RESULT_CLASS_SUCCESS
        if context["eligible_trainer_bookings"]:
            return "pt", self.RESULT_PT_SUCCESS
        return "gym", self.RESULT_GYM_SUCCESS

    @api.model
    def _persist_expected_failure(self, checkin, context):
        checkin_type, _result_code = self._result_contract(context)
        message = _("Check-in is not allowed.")
        checkin._transition(
            {"pending"},
            "failed",
            expected_version=checkin.version,
            values={
                "checkin_type": checkin_type,
                "result_code": self.RESULT_CHECKIN_NOT_ALLOWED,
                "remarks": message,
                "completed_at": fields.Datetime.now(),
            },
        )
        return checkin._kiosk_safe_projection()

    @api.model
    def _persist_r1_block(self, checkin, booking):
        scan_at = checkin.first_scan_at or checkin.checkin_time
        class_start = booking.class_start_datetime
        minutes_late = max(
            0.0,
            (self._normalize_scan_at(scan_at) - self._normalize_scan_at(class_start))
            .total_seconds()
            / 60.0,
        )
        self.env["member.checkin.alert"].sudo()._upsert_result(
            checkin,
            {
                "code": "R1",
                "severity": "red",
                "blocking": True,
                "staff_message": "Member arrived too late for the booked class.",
                "source_model": "class.booking",
                "source_res_id": booking.id,
                "safe_details": {
                    "class_start_at": fields.Datetime.to_string(class_start),
                    "scan_at": fields.Datetime.to_string(scan_at),
                    "minutes_late": round(minutes_late, 2),
                },
                "occurrence_key": "checkin:%s:R1:class.booking:%s"
                % (checkin.id, booking.id),
                "condition_key": "member:%s:R1:class.booking:%s"
                % (checkin.partner_id.id, booking.id),
                "evaluated_at": fields.Datetime.now(),
            },
        )
        checkin._transition(
            {"pending"},
            "blocked",
            expected_version=checkin.version,
            values={
                "checkin_type": "class",
                "result_code": self.RESULT_R1_CLASS_LATE,
                "origin_block_code": self.RESULT_R1_CLASS_LATE,
                "r1_class_booking_id": booking.id,
                "remarks": _("Please contact the front desk for assistance."),
            },
        )
        return checkin._kiosk_safe_projection()

    @api.model
    def _is_r1_late(self, booking, scan_at):
        booking.ensure_one()
        scan_at = self._normalize_scan_at(scan_at)
        class_start = self._normalize_scan_at(booking.class_start_datetime)
        grace = timedelta(
            minutes=booking.company_id.kiosk_late_class_grace_minutes
        )
        return scan_at > class_start + grace

    @api.model
    def _safe_response(self, checkin, message):
        return {
            "checkin_id": checkin.checkin_uuid or False,
            "status": checkin.state,
            "message": message,
        }

    @api.model
    def _resolve_checkin_context(self, member, branch, scan_at):
        """Resolve the complete legacy activity set and deterministic R1 candidate."""
        member = member.with_company(branch)
        partner_tz = member.tz or self.env.user.tz or "UTC"
        timezone = pytz.timezone(partner_tz)
        scan_utc = pytz.UTC.localize(scan_at) if scan_at.tzinfo is None else scan_at
        scan_local = scan_utc.astimezone(timezone)
        window_start = scan_local - timedelta(minutes=TIME_BLOCK_BUFFER_MINUTES)
        window_end = scan_local + timedelta(hours=TIME_BLOCK_RANGE_HOURS)
        window_start_utc = window_start.astimezone(pytz.UTC).replace(tzinfo=None)
        window_end_utc = window_end.astimezone(pytz.UTC).replace(tzinfo=None)

        class_bookings = member._find_eligible_class_bookings(
            window_start_utc, window_end_utc, scan_local
        )
        trainer_bookings = member._find_eligible_trainer_bookings(
            window_start_utc, window_end_utc, scan_local
        )
        canonical_pending = class_bookings.filtered(
            lambda booking: booking.state == "booked"
        ).sorted(key=lambda booking: (booking.class_start_datetime, booking.id))
        earliest_pending = canonical_pending[:1]
        if not earliest_pending:
            # Public kiosk users cannot read class bookings directly. Mirror
            # the existing scoped kiosk lookup while pinning sudo() to one
            # member, branch, pending state, and a finite overdue-only range.
            # Canonical candidates always win; this fallback only closes the
            # legacy 15-minute cutoff gap and cannot select bookings >4h old.
            r1_window_start = scan_at - timedelta(hours=TIME_BLOCK_RANGE_HOURS)
            earliest_pending = self.env["class.booking"].sudo().search(
                [
                    ("partner_id", "=", member.id),
                    ("company_id", "=", branch.id),
                    ("state", "=", "booked"),
                    ("class_start_datetime", ">=", r1_window_start),
                    ("class_start_datetime", "<", window_start_utc),
                ],
                order="class_start_datetime, id",
                limit=1,
            )

        gym_package = self.env["service.package"]
        if not class_bookings and not trainer_bookings:
            gym_package = self.env["service.package"]._get_usable_gym_package(
                member, branch, scan_at
            )

        return {
            "eligible_class_bookings": class_bookings,
            "eligible_trainer_bookings": trainer_bookings,
            "earliest_pending_class_booking": earliest_pending,
            "gym_package": gym_package,
            "partner_tz": partner_tz,
            "window_start": window_start,
            "window_end": window_end,
        }

    def _perform_class_effect(self, booking):
        """Delegate to the canonical class attendance/package implementation."""
        self.ensure_one()
        return self.partner_id._process_class_booking_checkin(
            booking, self, self.checkin_time
        )

    def _perform_gym_effect(self, package, scan_at=None):
        """Delegate to the canonical gym usage/package/entry-log implementation."""
        self.ensure_one()
        if not package:
            return False
        return self.partner_id._process_gym_usage_checkin(
            self, scan_at or self.checkin_time, service_package=package
        )
