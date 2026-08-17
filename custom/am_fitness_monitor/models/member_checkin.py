from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class MemberCheckinAlert(models.Model):
    _inherit = "member.checkin.alert"

    def _monitor_alert_projection(self):
        self.ensure_one()
        return {
            "id": self.id,
            "code": self.code,
            "severity": self.severity,
            "blocking": self.blocking,
            "staff_message": self.staff_message,
            "safe_details": self.safe_details or {},
            "evaluated_at": self.evaluated_at,
            "acknowledged": bool(self.acknowledged_at),
            "acknowledged_at": self.acknowledged_at,
        }


class MemberCheckin(models.Model):
    _inherit = "member.checkin"

    @api.model
    def _check_monitor_capability(self):
        if not self.env.user.has_group("am_fitness_monitor.group_kiosk_monitor"):
            raise AccessError(_("You are not allowed to use the check-in monitor."))
        return True

    @api.model
    def _check_allow_gym_capability(self):
        self._check_monitor_capability()
        if not self.env.user.has_group(
            "am_fitness_monitor.group_kiosk_allow_gym"
        ):
            raise AccessError(_("You are not allowed to authorize gym access."))
        return True

    @api.model
    def _check_financial_detail_capability(self):
        self._check_monitor_capability()
        if not self._has_financial_detail_capability():
            raise AccessError(_("You are not allowed to read accounting entries."))
        return True

    @api.model
    def _has_financial_detail_capability(self):
        return bool(
            self.env.user.has_group(
                "am_fitness_monitor.group_kiosk_financial_details"
            )
            and any(
                self.env.user.has_group(group)
                for group in (
                    "account.group_account_invoice",
                    "account.group_account_readonly",
                )
            )
        )

    @api.model
    def _get_authorized_monitor_branch(self, branch_id):
        self._check_monitor_capability()
        try:
            branch_id = int(branch_id)
        except (TypeError, ValueError):
            raise UserError(_("The requested branch is invalid."))
        branch = self.env["res.company"].browse(branch_id).exists()
        if not branch:
            raise UserError(_("The requested branch does not exist."))
        if branch not in self.env.user.company_ids or branch != self.env.company:
            raise AccessError(
                _("This branch is outside your current authorized company.")
            )
        return branch

    def _check_authorized_monitor_record(self):
        self.ensure_one()
        branch = self._get_authorized_monitor_branch(self.company_id.id)
        self.check_access_rule("read")
        return branch

    def _monitor_next_activity(self):
        self.ensure_one()
        candidates = []

        for booking in self.class_booking_ids | self.r1_class_booking_id:
            if not booking.class_start_datetime:
                continue
            schedule = booking.class_schedule_id
            candidates.append(
                (
                    booking.class_start_datetime,
                    "class",
                    booking.id,
                    {
                        "type": "class",
                        "name": (
                            schedule.class_id.name
                            if schedule.class_id
                            else _("Class")
                        ),
                        "start_at": booking.class_start_datetime,
                    },
                )
            )

        for booking in self.trainer_booking_ids:
            if not booking.datetime_start:
                continue
            candidates.append(
                (
                    booking.datetime_start,
                    "pt",
                    booking.id,
                    {
                        "type": "pt",
                        "name": _("Personal Training"),
                        "start_at": booking.datetime_start,
                    },
                )
            )

        if not candidates:
            return False
        return min(candidates, key=lambda candidate: candidate[:3])[3]

    def _monitor_next_package_expiry_map(self):
        result = {record.id: False for record in self}
        if not self:
            return result
        today = fields.Date.today()
        packages = self.env["service.package"].sudo().search(
            [
                ("partner_id", "in", self.partner_id.ids),
                ("product_id.division", "=", "fitness"),
                ("state", "in", ["new", "valid", "extended"]),
                ("qty", ">", 0),
            ]
        )
        packages_by_partner = {}
        for package in packages:
            packages_by_partner.setdefault(package.partner_id.id, []).append(
                package
            )
        for record in self:
            candidates = []
            for package in packages_by_partner.get(record.partner_id.id, []):
                if (
                    package.usage_branch_ids
                    and record.company_id not in package.usage_branch_ids
                ):
                    continue
                effective_expiry = package.extended_date or package.expiry_date
                if effective_expiry and effective_expiry >= today:
                    candidates.append((effective_expiry, package.id))
            if candidates:
                result[record.id] = min(candidates)[0]
        return result

    def _monitor_next_package_expiry(self):
        self.ensure_one()
        cached = self.env.context.get("monitor_next_package_expiry_by_checkin")
        if cached is not None:
            return cached.get(self.id, False)
        return self._monitor_next_package_expiry_map().get(self.id, False)

    def _monitor_safe_projection(self):
        self.ensure_one()
        alerts = self.alert_ids.sorted(
            key=lambda item: (item.evaluated_at, item.id), reverse=True
        )
        can_allow_gym, unavailable_reason = (
            self._monitor_allow_gym_availability()
        )
        return {
            "checkin_id": self.id,
            "checkin_uuid": self.checkin_uuid,
            "member_id": self.partner_id.id,
            "member_name": self.partner_id.name or "",
            "branch_id": self.company_id.id,
            "branch_name": self.company_id.name or "",
            "checkin_time": self.checkin_time,
            "state": self.state,
            "result_code": self.result_code or False,
            "origin_block_code": self.origin_block_code or False,
            "checkin_type": self.checkin_type or False,
            "allow_gym_state": self.allow_gym_state,
            "allow_gym_expires_at": self.allow_gym_expires_at,
            "next_activity": self._monitor_next_activity(),
            "next_package_expiry": self._monitor_next_package_expiry(),
            "alerts": [alert._monitor_alert_projection() for alert in alerts],
            "can_allow_gym": can_allow_gym,
            "allow_gym_unavailable_reason": unavailable_reason,
            "can_cancel_allow_gym": self._monitor_can_cancel_allow_gym(),
            "can_view_financial_details": self._has_financial_detail_capability(),
            "version": self.version,
            "sync_sequence": self.sync_sequence,
        }

    def _monitor_safe_projection_list(self):
        expiry_by_checkin = self._monitor_next_package_expiry_map()
        records = self.with_context(
            monitor_next_package_expiry_by_checkin=expiry_by_checkin
        )
        return [record._monitor_safe_projection() for record in records]

    @api.model
    def _monitor_policy_projection(self, branch):
        branch = branch.exists().ensure_one()
        return {
            "active_hours": branch.kiosk_monitor_active_hours,
            "page_size": branch.kiosk_monitor_sync_page_size,
        }

    def _monitor_can_allow_gym(self):
        return self._monitor_allow_gym_availability()[0]

    def _monitor_allow_gym_availability(self):
        self.ensure_one()
        if not (
            self.state == "blocked"
            and self.result_code == self.RESULT_R1_CLASS_LATE
            and self.origin_block_code == self.RESULT_R1_CLASS_LATE
            and self.allow_gym_state == "none"
        ):
            return False, False
        if not self.env.user.has_group(
            "am_fitness_monitor.group_kiosk_allow_gym"
        ):
            return False, "not_authorized"
        now = fields.Datetime.now()
        eligible = bool(
            self.env["service.package"]._get_usable_gym_package(
                self.partner_id, self.company_id, now
            )
        )
        return eligible, False if eligible else "no_eligible_package"

    def _monitor_can_cancel_allow_gym(self):
        self.ensure_one()
        return bool(
            self.env.user.has_group(
                "am_fitness_monitor.group_kiosk_allow_gym"
            )
            and self.state == "waiting_rescan"
            and self.allow_gym_state == "granted"
            and self.allow_gym_expires_at
            and self.allow_gym_expires_at >= fields.Datetime.now()
        )

    @api.model
    def monitor_get_queue(self, branch_id, filters=None, limit=100):
        branch = self._get_authorized_monitor_branch(branch_id)
        if filters is not None and not isinstance(filters, dict):
            raise ValidationError(_("Monitor filters must be an object."))
        filters = filters or {}
        unexpected = set(filters) - {"state", "result_code", "alert_code"}
        if unexpected:
            raise ValidationError(_("A requested monitor filter is unsupported."))
        try:
            limit = min(max(int(limit), 1), 100)
        except (TypeError, ValueError):
            raise UserError(_("The queue limit is invalid."))
        cutoff = fields.Datetime.now() - timedelta(
            hours=branch.kiosk_monitor_active_hours
        )
        alert_cutoff = fields.Datetime.now() - timedelta(hours=24)
        clauses = ["checkin.company_id = %s", "checkin.checkin_time >= %s"]
        params = [branch.id, cutoff]
        for key in ("state", "result_code"):
            if filters.get(key):
                clauses.append("checkin.%s = %%s" % key)
                params.append(filters[key])
        if filters.get("alert_code"):
            clauses.append(
                "EXISTS (SELECT 1 FROM member_checkin_alert alert "
                "WHERE alert.checkin_id = checkin.id AND alert.code = %s)"
            )
            params.append(filters["alert_code"])

        queue_now = fields.Datetime.now()
        package_exists_sql, package_params = self.env[
            "service.package"
        ]._usable_gym_package_exists_sql(
            "checkin.partner_id", branch, queue_now
        )
        actionable_sql = """
            (
                checkin.state = 'waiting_rescan'
                AND checkin.result_code = %s
                AND checkin.origin_block_code = %s
                AND checkin.allow_gym_state = 'granted'
                AND checkin.allow_gym_expires_at >= %s
            )
            OR (
                checkin.state = 'blocked'
                AND checkin.result_code = %s
                AND checkin.origin_block_code = %s
                AND checkin.allow_gym_state = 'none'
                AND {package_exists}
            )
        """.format(package_exists=package_exists_sql)
        r1 = self.RESULT_R1_CLASS_LATE
        priority_params = [
            r1,
            r1,
            queue_now,
            r1,
            r1,
        ] + package_params
        query = """
            SELECT checkin.id
              FROM member_checkin checkin
             WHERE {where_clause}
             ORDER BY CASE WHEN ({actionable_clause}) THEN 0 ELSE 1 END,
                      COALESCE(checkin.sync_sequence, 0) DESC,
                      checkin.id DESC
             LIMIT %s
        """.format(
            where_clause=" AND ".join(clauses),
            actionable_clause=actionable_sql,
        )
        self.flush_model()
        self.env["member.checkin.alert"].flush_model()
        self.env["service.package"].flush_model()
        self.env.cr.execute(query, params + priority_params + [limit])
        record_ids = [row[0] for row in self.env.cr.fetchall()]
        records = self.browse(record_ids)
        records.check_access_rights("read")
        records.check_access_rule("read")
        self.env.cr.execute(
            """
                SELECT checkin.id
                  FROM member_checkin checkin
                  JOIN member_checkin_alert alert
                    ON alert.checkin_id = checkin.id
                 WHERE checkin.company_id = %s
                   AND checkin.checkin_time >= %s
                   AND alert.acknowledged_at IS NULL
                 GROUP BY checkin.id, checkin.checkin_time
                 ORDER BY checkin.checkin_time DESC, checkin.id DESC
            """,
            [branch.id, alert_cutoff],
        )
        alert_records = self.browse([row[0] for row in self.env.cr.fetchall()])
        alert_records.check_access_rights("read")
        alert_records.check_access_rule("read")
        return {
            "items": records._monitor_safe_projection_list(),
            "alert_items": alert_records._monitor_safe_projection_list(),
            "policy": self._monitor_policy_projection(branch),
        }

    @api.model
    def monitor_sync(self, branch_id, after_sequence=0, limit=200):
        branch = self._get_authorized_monitor_branch(branch_id)
        try:
            after_sequence = max(int(after_sequence), 0)
            limit = min(max(int(limit), 1), 500)
        except (TypeError, ValueError):
            raise UserError(_("The monitor cursor or page size is invalid."))
        records = self.search(
            [
                ("company_id", "=", branch.id),
                ("sync_sequence", ">", after_sequence),
            ],
            order="sync_sequence asc, id asc",
            limit=limit,
        )
        return {
            "items": records._monitor_safe_projection_list(),
            "next_sequence": max(
                [after_sequence] + records.mapped("sync_sequence")
            ),
            "has_more": len(records) == limit,
            "server_time": fields.Datetime.now(),
        }

    def monitor_get_detail(self):
        self._check_authorized_monitor_record()
        result = self._monitor_safe_projection()
        result.update(
            {
                "server_time": fields.Datetime.now(),
            }
        )
        return result

    def action_allow_gym(self, expected_version):
        self._check_allow_gym_capability()
        self._check_authorized_monitor_record()
        actor = self.env.user
        checkin = self.sudo().with_company(self.company_id).with_context(
            monitor_actor_id=actor.id
        )
        checkin._grant_allow_gym_locked(expected_version, actor_id=actor.id)
        self.invalidate_recordset()
        return self.monitor_get_detail()

    def action_cancel_allow_gym(self, expected_version):
        self._check_allow_gym_capability()
        self._check_authorized_monitor_record()
        actor = self.env.user
        checkin = self.sudo().with_company(self.company_id).with_context(
            monitor_actor_id=actor.id
        )
        checkin._cancel_allow_gym_locked(expected_version, actor_id=actor.id)
        self.invalidate_recordset()
        return self.monitor_get_detail()

    def action_acknowledge_alert(self, alert_id):
        self._check_authorized_monitor_record()
        try:
            alert_id = int(alert_id)
        except (TypeError, ValueError):
            raise UserError(_("The alert identifier is invalid."))
        audit_checkin = self.sudo().with_company(self.company_id)
        audit_checkin._lock_for_update()
        audit_checkin.invalidate_recordset()
        self.env.cr.execute(
            "SELECT id FROM member_checkin_alert WHERE id = %s FOR UPDATE",
            [alert_id],
        )
        alert = self.env["member.checkin.alert"].browse(alert_id).exists()
        if not alert or alert.checkin_id != self:
            raise AccessError(_("This alert does not belong to this check-in."))
        alert.check_access_rule("read")
        if not alert.acknowledged_at:
            alert.sudo().write(
                {
                    "acknowledged_by_id": self.env.user.id,
                    "acknowledged_at": fields.Datetime.now(),
                }
            )
            alert.invalidate_recordset()
            audit_checkin._advance_audit_revision_locked()
        self.invalidate_recordset()
        return self._monitor_safe_projection()

    def monitor_get_unpaid_invoice_details(self):
        self._check_financial_detail_capability()
        self._check_authorized_monitor_record()
        invoice_model = self.env["account.move"]
        invoice_model.check_access_rights("read")
        invoices = self._get_o1_unpaid_customer_invoices().filtered(
            lambda invoice: invoice.company_id == self.company_id
        )[:100]
        invoices.check_access_rule("read")
        return [
            {
                "invoice_number": invoice.name,
                "invoice_date": invoice.invoice_date,
                "due_date": invoice.invoice_date_due,
                "currency": invoice.currency_id.name,
                "residual": invoice.amount_residual,
                "payment_state": invoice.payment_state,
            }
            for invoice in invoices
        ]
