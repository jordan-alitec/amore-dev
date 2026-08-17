import datetime
from http.cookiejar import UTC_ZONES
import calendar

from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging
from datetime import timedelta
from pytz import UTC
import pytz

_logger = logging.getLogger(__name__)

EDIT_STATES = {"confirmed": [("readonly", False)]}
COLOR = {
    "book": "#9E9E9E",
    "absent": "#f98f90",
    "checked_in": "#95abf0",
    "complete": "#bddab3",
    "cancelled": "#dea520",
}

TZ = 8

# Booking states that occupy time on the calendar and must be considered for conflicts
OCCUPYING_STATES = ["book", "checked_in", "complete"]
LOCKED_CALENDAR_MOVE_STATES = ["complete", "cancelled"]


class TrainerBooking(models.Model):
    _name = "trainer.booking"
    _description = "Trainer Booking"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "datetime_start desc"

    name = fields.Char(string="name", store=False, compute="_compute_name")
    partner_id = fields.Many2one("res.partner", "Member", tracking=True)
    datetime_start = fields.Datetime(
        "Start", tracking=True, states={}, help="Used in calendar"
    )
    datetime_end = fields.Datetime(
        "End", tracking=True, states={}, help="Used in calendar"
    )
    booking_date = fields.Date("Booking Date", states={})
    trainer_id = fields.Many2one("hr.employee", "Trainer", tracking=True)
    trainer_name_display = fields.Char(
        string="Trainer Display", compute="_compute_trainer_name_display", readonly=True
    )
    start_hour = fields.Selection(
        [
            ("10", "10am"),
            ("11", "11am"),
            ("12", "12pm"),
            ("13", "1pm"),
            ("14", "2pm"),
            ("15", "3pm"),
            ("16", "4pm"),
            ("17", "5pm"),
            ("18", "6pm"),
            ("19", "7pm"),
            ("20", "8pm"),
            ("21", "9pm"),
            ("22", "10pm"),
        ],
        string="Start Hour",
    )

    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        readonly=True,
        default=lambda self: self.env.company,
    )

    start_minute = fields.Selection([("0", "00")], string="Start Minute", default="0")

    end_hour = fields.Selection(
        [
            ("10", "10am"),
            ("11", "11am"),
            ("12", "12pm"),
            ("13", "1pm"),
            ("14", "2pm"),
            ("15", "3pm"),
            ("16", "4pm"),
            ("17", "5pm"),
            ("18", "6pm"),
            ("19", "7pm"),
            ("20", "8pm"),
            ("21", "9pm"),
            ("22", "10pm"),
        ],
        string="End Hour",
    )

    end_minute = fields.Selection([("0", "00")], string="End Minute", default="0")

    start_time_display = fields.Char(
        string="Start Time", compute="_compute_formatted_times", store=True
    )
    end_time_display = fields.Char(
        string="End Time", compute="_compute_formatted_times", store=True
    )
    color = fields.Char(string="Color", compute="_compute_color")
    state = fields.Selection(
        [
            ("open", "Open"),
            ("book", "Confirmed"),
            ("checked_in", "Checked In"),
            ("absent", "No Show"),
            ("complete", "Completed"),
            ("cancelled", "Cancelled"),
        ],
        string="Status",
        default="book",
        readonly=True,
        copy=False,
    )

    # For display purpose
    member_name = fields.Char(related="partner_id.name")
    membership = fields.Char(related="partner_id.membership")
    mobile = fields.Char(related="partner_id.mobile")

    trainer_checkin_time = fields.Datetime(string="Trainer Check In")
    member_checkin_time = fields.Datetime(string="Member Check In")
    created_by_employee_id = fields.Many2one("hr.employee", "Booked By", readonly=True, tracking=True)

    @api.model
    def _normalize_booking_datetime(self, value):
        if not value:
            return value
        if isinstance(value, str):
            return fields.Datetime.from_string(value)
        return value

    @api.model
    def _validate_partner_package_requirements(self, partner, start_dt):
        start_dt = self._normalize_booking_datetime(start_dt)
        if not partner or not start_dt:
            return

        pt_package = partner.get_single_pt_package(booking_date=start_dt)
        if not pt_package:
            raise ValidationError("No valid PT package found for the member")
        if not partner.has_valid_pt_package(booking_date=start_dt):
            raise ValidationError(
                "Member %s does not have enough PT entries for another booking."
                % (partner.name,)
            )

        requires_fitness = False
        if pt_package.product_id:
            product_tmpl = pt_package.product_id.product_tmpl_id
            requires_fitness = getattr(
                product_tmpl, "required_fitness_package", False
            )

        if requires_fitness and not partner.has_valid_gym_package(
            booking_date=start_dt.date(),
            peak_periods=False,
        ):
            suspension_message = False
            if hasattr(partner, "_get_fitness_suspension_booking_block_message"):
                suspension_message = partner._get_fitness_suspension_booking_block_message(
                    start_dt.date()
                )
            if suspension_message:
                raise ValidationError(suspension_message)
            raise ValidationError(
                "Member %s requires a valid fitness package to book this "
                "PT session, but none was found." % (partner.name,)
            )

    @api.model
    def _get_pt_booking_date_window(self):
        today = fields.Date.context_today(self)
        next_month = today.month + 1
        next_month_year = today.year
        if next_month > 12:
            next_month = 1
            next_month_year += 1
        next_month_last_day = calendar.monthrange(next_month_year, next_month)[1]
        max_date = fields.Date.from_string(
            f"{next_month_year:04d}-{next_month:02d}-{next_month_last_day:02d}"
        )
        return today, max_date

    @api.model
    def _validate_pt_booking_date_window(self, datetime_start, has_partner_booking=False):
        if not has_partner_booking or not datetime_start:
            return

        if isinstance(datetime_start, str):
            datetime_start = fields.Datetime.from_string(datetime_start)

        booking_date = fields.Datetime.context_timestamp(self, datetime_start).date()
        min_date, max_date = self._get_pt_booking_date_window()
        if booking_date < min_date or booking_date > max_date:
            raise ValidationError(
                "PT session date must be between %s and %s."
                % (
                    min_date.strftime("%d/%m/%Y"),
                    max_date.strftime("%d/%m/%Y"),
                )
            )

    @api.model
    def _action_cron_move_slot_state(self, date=None):
        """
        Cron helper to move old PT slots to their final states.

        Behaviour is aligned with fitness `class.booking.apply_penalty`:
        - Work on a date-window (penalty day window) instead of only "now".
        - For the targeted window:
          * `open` slots (no one booked) → `cancelled`
          * `book` slots (member booked but did not show) → mark as NO SHOW
            and apply PT / fitness penalty logic via `_action_mark_pt_slot_absent`.
        """
        if not date:
            date = fields.Date.context_today(self)

        # Build a penalty-day style window, similar to fitness:
        #   begin = local midnight of `date` (TZ) shifted to UTC and moved to next day
        #   end   = begin - 5 days - 1 minute (older safety window)
        begin_datetime_tz = datetime.datetime(
            date.year, date.month, date.day, 0, 0, 0
        ) - datetime.timedelta(hours=TZ) + datetime.timedelta(days=1)
        end_datetime_tz = begin_datetime_tz - datetime.timedelta(days=5) - datetime.timedelta(
            minutes=1
        )

        bookings = self.sudo().search(
            [
                ("datetime_start", "<=", begin_datetime_tz),
                ("datetime_start", ">=", end_datetime_tz),
                ("state", "in", ["open", "book"]),
            ]
        )

        for booking in bookings:
            # When open which means no one booked, mark it as cancelled
            # If booked but didn`t come, mark as absent / no show and apply penalties
            
            booking.action_mark_pt_slot_absent()

    # Allow user to cancel the booking for the member
    # Over here we do check to avoid
    def action_cancel_trainer_booking(self):
        """Cancel a trainer booking.

        - **Member rule**: member-initiated cancellations must be done at least
          24 hours before the session start time.
        - **Trainer / manager rule**: authenticated trainer (of this booking)
          or branch manager can cancel without time limit.
        - **Package rule**: if a package usage has already been deducted for
          this booking, it must be refunded (service/credit returned).
        """
        user = self.env.user
        now = fields.Datetime.now()

        for rec in self:
            # Pop Up error when trying to cancel a cancelled order
            if rec.state == "cancelled":
                raise ValidationError(
                    "You are not allowed to cancel a cancelled booking."
                )

            # ---- Time window rule (24 hours for members) -------------------
            if rec.datetime_start:
                cutoff_dt = rec.datetime_start - timedelta(hours=24)

                # Privileged users: branch manager or the trainer of this booking
                is_branch_manager = user.has_group("am_master.group_branch_manager") or (
                    self.env.ref('am_view_access.cap_fitness_booking_override', raise_if_not_found=False)
                    and user.has_group('am_view_access.cap_fitness_booking_override')
                )
                is_trainer = (
                    rec.trainer_id
                    and rec.trainer_id.user_id
                    and rec.trainer_id.user_id.id == user.id
                )

                # If after cutoff and not privileged, block the cancellation
                if now > cutoff_dt and not (is_branch_manager or is_trainer):
                    raise ValidationError(
                        "You can only cancel a trainer booking at least 24 hours "
                        "before the session start time. Please contact staff to "
                        "cancel this booking."
                    )

            # Set booking state to cancelled
            rec.state = "cancelled"

            # Log manual cancellation time and user in chatter
            cancel_time = fields.Datetime.now()
            user_name = user.display_name or user.name
            msg = "Trainer booking cancelled at %s by %s." % (
                fields.Datetime.to_string(cancel_time),
                user_name,
            )
           

            # ---- Return any reserved PT slots (legacy reservation logic) ---
            reservation = (
                self.env["service.package.reservation"]
                .sudo()
                .search(
                    [
                        ("booking_id", "=", rec.id),
                        ("package_id.partner_id", "=", rec.partner_id.id),
                        ("state", "!=", "cancelled"),
                    ],
                    limit=1,
                )
            )
            if reservation:
                # If the reservation was already deducted, put the qty back
                if hasattr(reservation, "package_id") and reservation.state in (
                    "checked_in",
                    "reserved",
                ):
                    # For PT-specific reservation states we restore qty
                    if reservation.package_id:
                        reservation.package_id.qty += reservation.qty

                reservation.state = "cancelled"

            # ---- Return the package usage (refund) -------------------------
            # If a package usage was already created/confirmed for this booking,
            # cancel it to refund the service/credit back to the member.
            if rec.partner_id and rec.datetime_start and rec.datetime_end and rec.trainer_id:
                package_usages = rec._get_pt_package_usages().filtered(lambda usage: usage.state == "used")
                for usage in package_usages:
                    # button_cancel will automatically refund qty/amount
                    usage.button_cancel()

                # If this PT product requires fitness package, also refund the
                # fitness package usage that was created specifically for this
                # booking (pt_booking_id link).
                requires_fitness = False
                if package_usages:
                    # Infer requirement from the PT service package product template
                    pt_service_pkg = package_usages[0].service_package_id
                    if pt_service_pkg and pt_service_pkg.product_id:
                        pt_tmpl = pt_service_pkg.product_id.product_tmpl_id
                        requires_fitness = bool(
                            getattr(pt_tmpl, "required_fitness_package", False)
                        )

                if requires_fitness and "pt_booking_id" in self.env["package.usage"]._fields:
                    fitness_usages = self.env["package.usage"].search(
                        [
                            ("pt_booking_id", "=", rec.id),
                            ("is_fitness", "=", True),
                            ("state", "in", ["used", "draft"]),
                        ]
                    )
                    for f_usage in fitness_usages:
                        f_usage.button_cancel()

    @api.model
    def check_in_fitness_package(self, member_number):
        """
        Legacy API used by the fitness kiosk/mobile flows.

        This API only *lists* eligible PT bookings; the real check-in logic
        (package deduction, state update, member.checkin creation, etc.)
        lives in the shared `res.partner` PT check-in helpers and is
        reused by the explicit back-door check-in action below.
        """
        # Find the partner by membership number
        partner = self.env["res.partner"].search(
            [("membership", "=ilike", member_number)], limit=1
        )
        if not partner:
            return {
                "success": False,
                "message": "Member not found. Please check your membership number.",
            }

        start_datetime, end_datetime = self.env["class.period"].now_period()

        # Find all trainer bookings for this partner in 'book' state
        bookings = self.env["trainer.booking"].search(
            [
                ("partner_id", "=", partner.id),
                ("state", "=", "book"),
                ("datetime_start", ">=", start_datetime),
                ("datetime_start", "<=", end_datetime),
            ]
        )
        if not bookings:
            bookings_array = []
        else:
            bookings_array = [
                {
                    "trainer_name": booking.trainer_id.name,
                    "id": booking.id,
                    "start_time": pytz.utc.localize(booking.datetime_start).astimezone(
                        pytz.timezone(self.env.user.tz)
                    ),
                    "end_time": pytz.utc.localize(booking.datetime_end).astimezone(
                        pytz.timezone(self.env.user.tz)
                    ),
                    "state": booking.state,
                }
                for booking in bookings
            ]

        return {
            "success": True,
            "message": f"{len(bookings)} trainer booking(s) checked in for member {partner.name}.",
            "partner": {
                "id": partner.id,
                "name": partner.name,
            },
            "bookings": bookings_array,
        }

    def action_employee_backdoor_checkin(self):
        """Delegate the button to an installed check-in lifecycle owner."""
        self.ensure_one()
        if not self.partner_id:
            raise UserError("No member is linked to this trainer booking.")
        return self._terminal_backdoor_checkin()

    def _terminal_backdoor_checkin(self):
        raise UserError(
            "A check-in lifecycle module is required for this action."
        )

    # @api.depends('datetime_start', 'trainer_id')
    def _compute_name(self):
        for rec in self:
            if not rec.datetime_start:
                rec.name = ""
                continue
            
            date_utc = (
                pytz.UTC.localize(rec.datetime_start)
                if rec.datetime_start.tzinfo is None
                else rec.datetime_start
            )
            user_tz = date_utc.astimezone(pytz.timezone(self.env.user.tz or "UTC"))
            formatted_datetime = user_tz.strftime("%d/%m/%Y %I:%M %p")
            # Use sudo() to bypass multi-company restrictions when accessing trainer name
            trainer_name = ""
            rec.name = f" {formatted_datetime} | {trainer_name} "

    @api.depends("trainer_id")
    def _compute_trainer_name_display(self):
        for record in self:

            if record.trainer_id:
                # Use sudo() to bypass multi-company restrictions when accessing trainer data
                employee = record.trainer_id.sudo()
                trainer_name = employee.name
                barcode = employee and employee.barcode or ""
                if not barcode:
                    record.trainer_name_display = trainer_name
                else:
                    record.trainer_name_display = f"{trainer_name}\n{barcode}".strip()
            else:
                record.trainer_name_display = "N/A"

    @api.depends("state")
    def _compute_color(self):
        for record in self:
            record.color = COLOR.get(record.state, "#bdbdbd")

    @api.depends("start_hour", "start_minute", "end_hour", "end_minute")
    def _compute_formatted_times(self):
        for record in self:
            if record.start_hour and record.start_minute:
                hour = int(record.start_hour)
                period = "AM" if hour < 12 else "PM"
                if hour > 12:
                    hour -= 12
                elif hour == 0:
                    hour = 12

                record.start_time_display = (
                    f"{hour}:{record.start_minute.zfill(2)} {period}"
                )
            else:
                record.start_time_display = False

            if record.end_hour and record.end_minute:
                hour = int(record.end_hour)
                period = "AM" if hour < 12 else "PM"
                if hour > 12:
                    hour -= 12
                elif hour == 0:
                    hour = 12

                record.end_time_display = (
                    f"{hour}:{record.end_minute.zfill(2)} {period}"
                )
            else:
                record.end_time_display = False

    @api.onchange("datetime_start")
    def _onchange_datetime_start(self):
        for record in self:
            if record.datetime_start:
                record.datetime_end = record.datetime_start + timedelta(hours=1)

    @api.constrains("datetime_start", "datetime_end")
    def _check_one_hour_interval(self):
        for record in self:
            if record.datetime_start and record.datetime_end:
                delta = record.datetime_end - record.datetime_start

                if delta != timedelta(hours=1):
                    raise ValidationError("The booking must be exactly 1 hour long.")

    def action_plan_trainer_booking(self):

        vals = {
            "start_hour": "10",
        }

        odoobot = self.env.ref("base.user_root")
        wiz_id = self.env["wiz.edit.timeslot"].with_user(odoobot).create(vals)
        # Add context current user as default trainer if exist
        user = self.env.user
        employee_id = False

        if user.employee_id and user.employee_id.trainer_booking:
            employee_id = user.employee_id.id

        return {
            "type": "ir.actions.act_window",
            "name": "Booking Details",
            "res_model": "wiz.edit.timeslot",
            "res_id": wiz_id.id,
            "context": {"default_trainer_id": employee_id},
            "view_mode": "form",
            "target": "new",
        }

    def action_view_booking(self):
        self.ensure_one()
        view = self.env.ref("am_personal_trainer.trainer_booking_view_form_status_popup")
        return {
            "type": "ir.actions.act_window",
            "name": "Trainer Booking",
            "view_mode": "form",
            "res_model": "trainer.booking",
            "views": [(view.id, "form")],
            "view_id": view.id,
            "target": "new",
            "res_id": self.id,
        }

    def _get_overlap_domain(self, start_datetime, end_datetime):
        """Return a domain fragment for overlapping intervals.
        Overlap exists when (start < other_end) and (end > other_start).
        Back-to-back (end == other_start) is allowed.
        """
        return [
            ("datetime_start", "<", end_datetime),
            ("datetime_end", ">", start_datetime),
        ]

    def _has_trainer_conflict(
        self, trainer_id, start_datetime, end_datetime, company_id, exclude_id=None
    ):
        if not trainer_id or not start_datetime or not end_datetime or not company_id:
            return False
        domain = [
            ("trainer_id", "=", trainer_id),
            ("company_id", "=", company_id),
            ("state", "in", OCCUPYING_STATES),
        ] + self._get_overlap_domain(start_datetime, end_datetime)
        if exclude_id:
            domain.append(("id", "!=", exclude_id))
        return bool(self.search(domain, limit=1))

    def _has_member_conflict(
        self, partner_id, start_datetime, end_datetime, company_id, exclude_id=None
    ):
        if not partner_id or not start_datetime or not end_datetime or not company_id:
            return False
        domain = [
            ("partner_id", "=", partner_id),
            ("state", "in", OCCUPYING_STATES),
            ("datetime_start", "<", end_datetime),
            ("datetime_end", ">=", start_datetime),
        ]
        if exclude_id:
            domain.append(("id", "!=", exclude_id))
        return bool(self.search(domain, limit=1))

    def _check_trainer_calendar_availability(self):
        for record in self:
            if record.state not in OCCUPYING_STATES:
                continue
            if not record.trainer_id or not record.datetime_start or not record.datetime_end:
                continue

            domain = [
                ("employee_id", "=", record.trainer_id.id),
                ("off_day", "=", False),
                ("available_datetime_start", "<=", record.datetime_start),
                ("available_datetime_end", ">=", record.datetime_end),
            ]
            has_slot = bool(
                self.env["employee.calendar.available"].sudo().search(domain, limit=1)
            )
            if not has_slot:
                raise ValidationError(
                    "Trainer %s is not available in employee calendar between %s to %s."
                    % (
                        record.trainer_id.name,
                        fields.Datetime.context_timestamp(
                            record, record.datetime_start
                        ).strftime("%d-%m-%Y %I:%M:%S %p"),
                        fields.Datetime.context_timestamp(
                            record, record.datetime_end
                        ).strftime("%I:%M:%S %p"),
                    )
                )

    @api.constrains(
        "trainer_id",
        "partner_id",
        "datetime_start",
        "datetime_end",
        "state",
        "company_id",
    )
    def _check_trainer_and_member_availability(self):
        for record in self:
            record._validate_pt_booking_date_window(
                record.datetime_start, has_partner_booking=bool(record.partner_id)
            )

            # Only validate for occupying states and when all fields are present
            if record.state not in OCCUPYING_STATES:
                continue
            if not record.datetime_start or not record.datetime_end:
                continue

            #record._check_trainer_calendar_availability()

            # Trainer conflict
            if record.trainer_id and self._has_trainer_conflict(
                record.trainer_id.id,
                record.datetime_start,
                record.datetime_end,
                record.company_id.id,
                exclude_id=record.id,
            ):
                raise ValidationError(
                    "Trainer %s is not available between %s  to  %s."
                    % (
                        record.trainer_id.name,
                        fields.Datetime.context_timestamp(
                            record, record.datetime_start
                        ).strftime("%d-%m-%Y  %I:%M:%S %p"),
                        fields.Datetime.context_timestamp(
                            record, record.datetime_end
                        ).strftime("%I:%M:%S %p"),
                    )
                )

            # Cross-module availability (e.g., class bookings)
            if (
                record.partner_id
                and not record.partner_id.with_company(record.company_id).check_member_availability(
                    record.datetime_start,
                    record.datetime_end,
                    exclude_model="trainer.booking",
                    exclude_id=record.id,
                )
            ):
                conflict_message = record.partner_id._get_member_activity_conflict_message(
                    record.datetime_start,
                    record.datetime_end,
                    exclude_model="trainer.booking",
                    exclude_id=record.id,
                    target_company=record.company_id,
                )
                raise ValidationError(
                    conflict_message
                    or "Member %s has another activity between %s  to  %s."
                    % (
                        record.partner_id.name,
                        fields.Datetime.context_timestamp(
                            record, record.datetime_start
                        ).strftime("%d-%m-%Y  %I:%M:%S %p"),
                        fields.Datetime.context_timestamp(
                            record, record.datetime_end
                        ).strftime("%I:%M:%S %p"),
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            start_dt = vals.get("datetime_start")
            end_dt = vals.get("datetime_end")
            state = vals.get("state", "book")
            company_id = vals.get("company_id") or self.env.company.id
            trainer_id = vals.get("trainer_id")
            partner_id = vals.get("partner_id")
            partner = self.env["res.partner"].browse(partner_id)

            if partner_id and start_dt:
                self._validate_pt_booking_date_window(
                    start_dt, has_partner_booking=bool(partner_id)
                )

            if state in OCCUPYING_STATES and start_dt and end_dt:
                if trainer_id and self._has_trainer_conflict(
                    trainer_id, start_dt, end_dt, company_id
                ):
                    trainer = self.env["hr.employee"].browse(trainer_id)
                    raise ValidationError(
                        "Trainer %s is not available between %s to %s."
                        % (
                            trainer.name,
                            fields.Datetime.context_timestamp(
                                self.env.user, fields.Datetime.from_string(start_dt)
                            ).strftime("%d-%m-%Y %I:%M:%S %p"),
                            fields.Datetime.context_timestamp(
                                self.env.user, fields.Datetime.from_string(end_dt)
                            ).strftime("%I:%M:%S %p"),
                        )
                    )

                if partner_id:
                    member = self.env["res.partner"].browse(partner_id)
                    if member and not member.with_company(company_id).check_member_availability(
                        start_dt,
                        end_dt,
                        exclude_model="trainer.booking",
                        exclude_id=False,
                    ):
                        conflict_message = member._get_member_activity_conflict_message(
                            start_dt,
                            end_dt,
                            exclude_model="trainer.booking",
                            exclude_id=False,
                            target_company=company_id,
                        )
                        raise ValidationError(
                            conflict_message
                            or "Member %s is not available between %s and %s."
                            % (
                                member.name,
                                fields.Datetime.context_timestamp(
                                    self.env.user, fields.Datetime.from_string(start_dt)
                                ).strftime("%d-%m-%Y %I:%M:%S %p"),
                                fields.Datetime.context_timestamp(
                                    self.env.user, fields.Datetime.from_string(end_dt)
                                ).strftime("%I:%M:%S %p"),
                            )
                        )

                    self._validate_partner_package_requirements(
                        partner, fields.Datetime.from_string(start_dt)
                    )

        records = super(TrainerBooking, self).create(vals_list)
        records._check_trainer_and_member_availability()
        return records

    def write(self, vals):
        if {"datetime_start", "datetime_end"} & set(vals):
            locked_bookings = self.filtered(
                lambda booking: booking.state in LOCKED_CALENDAR_MOVE_STATES
            )
            if locked_bookings:
                raise ValidationError(
                    "Completed or cancelled trainer bookings cannot be moved in the calendar."
                )
        for record in self:
            state = vals.get("state", record.state)
            partner = (
                self.env["res.partner"].browse(vals["partner_id"])
                if "partner_id" in vals and vals.get("partner_id")
                else record.partner_id
            )
            start_dt = vals.get("datetime_start") or record.datetime_start
            if state in OCCUPYING_STATES and partner and start_dt:
                self._validate_partner_package_requirements(partner, start_dt)
        res = super(TrainerBooking, self).write(vals)
        # Re-validate on updates; will rollback if invalid
        for record in self:
            start_dt = vals.get("datetime_start") or record.datetime_start
            record._validate_pt_booking_date_window(
                start_dt, has_partner_booking=bool(record.partner_id)
            )
            record._check_trainer_and_member_availability()
        return res

    @api.constrains("member_checkin_time", "trainer_checkin_time")
    def _check_member_and_trainer_checkin_time(self):
        for record in self:

            if record.member_checkin_time and record.state in ["book", "checked_in"]:
                record._create_package_usage_if_needed()
                if record.state == "book":
                    record.state = "checked_in"


    def action_apply_absent(self):
        '''
        Apply the absent penalty to the PT package before class start
        '''

        for record in self:
            if record.state == "book":
                record.action_mark_pt_slot_absent()

                
    def action_mark_pt_slot_absent(self):
        """
        Mark a booked PT slot as **No Show** and ensure the PT package is
        deducted for the member.

        This is intended to be called from the cron `_action_cron_move_slot_state`
        for bookings that are still in `book` state after the session time.

        Business rules:
        - Only process bookings in `book` state.
        - Only mark as no‑show if the session start time is at least 24 hours
          in the past.
        - Create a PT `package.usage` record (if not already created) so that
          the member is charged for the missed session.
        """
        now = fields.Datetime.now()

        for booking in self:
            # Only affect still-booked records
            if booking.state != "book":
                continue

            # Require a concrete session start time
            if not booking.datetime_start:
                continue

            if booking.datetime_start > now:
                raise ValidationError(
                    "You can only mark a trainer booking as no show after the session start time."
                )

            # Mark as no-show / absent
            booking.state = "absent"

            # Deduct PT package usage if it hasn't been created yet
            booking._create_package_usage_if_needed()

            # If this PT product requires a fitness package, apply a fitness
            # penalty-day style usage for unlimited fitness packages,
            # mirroring fitness `class.booking.set_forfeited`.
            requires_fitness = False
            pt_service_package = booking.partner_id.get_single_pt_package(
                booking.datetime_start
            )
            if pt_service_package and pt_service_package.product_id:
                pt_tmpl = pt_service_package.product_id.product_tmpl_id
                requires_fitness = bool(
                    getattr(pt_tmpl, "required_fitness_package", False)
                )

            if requires_fitness and hasattr(booking.partner_id, "get_single_gym_package"):
                gym_package_dict = booking.partner_id.get_single_gym_package()
                if gym_package_dict and gym_package_dict.get("id"):
                    fitness_package = self.env["service.package"].browse(
                        gym_package_dict["id"]
                    )

                    # For unlimited fitness packages (qty very large), record a
                    # penalty day instead of consuming an entry.
                    if (
                        fitness_package.division == "fitness"
                        and fitness_package.qty > 5000
                    ):
                        vals = fitness_package.fitness_package_usage_prepare_vals(
                            deduction_datetime=booking.datetime_start
                        )
                        vals["qty"] = 0
                        vals["penalty_day"] = 1
                        penalty_usage = self.env["package.usage"].create(vals)
                        penalty_usage.button_confirm()
                        # Recompute penalty_day and fitness_package_expiry_date
                        fitness_package.update_penalty_days()

            # Log in chatter for audit trail
            msg = "Trainer booking marked as NO SHOW at %s." % (
                fields.Datetime.to_string(now),
            )
            booking.message_post(body=msg)

    def _create_package_usage_if_needed(self):
        """Create package usage if the booking was checked in but not completed"""
        self.ensure_one()

        # Check if package usage already exists
        existing_usage = self._get_pt_package_usages()

        service_package = self.partner_id.get_single_pt_package(
            booking_date=self.datetime_start
        )
        if not existing_usage and service_package:
            # Create package usage similar to check-in process
            vals = self._prepare_package_usage_vals()
            vals["qty"] = 1

            vals["service_package_id"] = service_package.id
            package_usage = self.env["package.usage"].create(vals)
            package_usage.button_confirm()
            return package_usage
        return existing_usage[:1]

    def _get_pt_package_usages(self):
        self.ensure_one()
        usage_model = self.env["package.usage"]
        if "pt_booking_id" in usage_model._fields:
            return usage_model.search([("pt_booking_id", "=", self.id)])

        return usage_model.search(
            [
                ("partner_id", "=", self.partner_id.id),
                ("start_datetime", "=", self.datetime_start),
                ("end_datetime", "=", self.datetime_end),
                ("trainer_id", "=", self.trainer_id.id),
            ]
        )

    def _prepare_package_usage_vals(self):
        """
        Prepare the values for the package usage
        :return:
        """

        self.ensure_one()
        vals = {
            "partner_id": self.partner_id.id,
            "start_datetime": self.datetime_start,
            "end_datetime": self.datetime_end,
            "package_type": "service",
            "is_fitness": False,
            "qty": 0,
            "company_code": self.company_id.name,
            "product_activity_id": False,
            "credit_package_id": False,
            "trainer_id": self.trainer_id.id,
            "deduction_date": fields.Datetime.context_timestamp(
                self, self.datetime_start
            ).date(),
            "employee_id": self.trainer_id.id,
            "deductor_id": False,
        }
        if "pt_booking_id" in self.env["package.usage"]._fields:
            vals["pt_booking_id"] = self.id
        return vals

    def action_checkin_pt_slot(self):
        try:
            reservation = (
                self.env["service.package.reservation"]
                .sudo()
                .search([("booking_id", "=", self.id), ("state", "=", "book")])
            )
            pt_package = reservation.package_id if reservation else self.partner_id.get_single_pt_package(
                booking_date=self.datetime_start
            )
            if pt_package:
                vals = self._prepare_package_usage_vals()
                vals["qty"] = 1
                vals["service_package_id"] = pt_package.id
                vals["product_activity_id"] = pt_package._get_product_activity_id()

                # Check if fitness package is required for this PT session
                requires_fitness = False
                if pt_package.product_id:
                    product_tmpl = pt_package.product_id.product_tmpl_id
                    requires_fitness = getattr(
                        product_tmpl, "required_fitness_package", False
                    )

                if requires_fitness and not self.partner_id.has_valid_gym_package(
                    booking_date=self.datetime_start.date(),
                    peak_periods=False,
                ):
                    suspension_message = False
                    if hasattr(
                        self.partner_id, "_get_fitness_suspension_booking_block_message"
                    ):
                        suspension_message = (
                            self.partner_id._get_fitness_suspension_booking_block_message(
                                self.datetime_start.date()
                            )
                        )
                    if suspension_message:
                        return {
                            "success": False,
                            "message": suspension_message,
                        }
                    return {
                        "success": False,
                        "message": f"Member {self.partner_id.name} requires a valid fitness package for this PT session but none found.",
                    }

                # Create PT package usage
                package_usage = self._get_pt_package_usages()
                if not package_usage:
                    package_usage = self.env["package.usage"].create(vals)
                for usage in package_usage.filtered(lambda usage: usage.state == "draft"):
                    usage.button_confirm()

                # If fitness package is required, also create fitness package usage
                if requires_fitness:
                    gym_package_dict = self.partner_id.get_single_gym_package()

                    if gym_package_dict and gym_package_dict.get("id"):
                        fitness_package = self.env["service.package"].browse(
                            gym_package_dict["id"]
                        )
                        checkin_time = fields.Datetime.now()
                        deduction_date = (checkin_time + timedelta(hours=8)).date()
                        existing_fitness_usage = self.env["package.usage"].search(
                            [
                                ("partner_id", "=", self.partner_id.id),
                                ("package_type", "=", "service"),
                                ("service_package_id", "=", fitness_package.id),
                                ("deduction_date", "=", deduction_date),
                                ("qty", "=", 1),
                                ("state", "in", ["used", "draft"]),
                            ],
                            limit=1,
                        )
                        if not existing_fitness_usage:
                            fitness_usage = fitness_package.get_same_day_package_usage(
                                deduction_datetime=checkin_time,
                                trainer_id= self.trainer_id.id,
                            )
                            # Link to PT booking only if created here
                            if fitness_usage and "pt_booking_id" in fitness_usage._fields:
                                fitness_usage.pt_booking_id = self.id
                            if fitness_usage and fitness_usage.state == "draft":
                                fitness_usage.button_confirm()

                if reservation:
                    reservation.unlink()
                self.state = "checked_in"
                return {
                    "success": True,
                    "required_fitness_package": requires_fitness,
                    "member": {
                        "name": self.partner_id.name,
                        "partner_id": self.partner_id.id,
                    },
                }

            return {"success": False, "message": "No valid PT package found"}
        except Exception as e:
            return {"success": False, "message": str(e)}

    def action_open_attendance_wizard(self):
        """Open trainer attendance registration wizard"""
        self.ensure_one()

        if not self.trainer_id:
            raise UserError("No trainer assigned to this booking")

        if self.state not in ["book", "checked_in"]:
            raise UserError(
                "You can only complete a booking that is confirmed or checked in"
            )

        wizard = self.env["wiz.trainer.attendance.registration"].create(
            {
                "trainer_booking_id": self.id,
                "expected_trainer_id": self.trainer_id.id,
                # Auto-fill badge from the expected trainer's Staff ID (barcode)
                "badge": self.trainer_id.barcode or False,
            }
        )

        return {
            "type": "ir.actions.act_window",
            "name": "Trainer Attendance Registration",
            "res_model": "wiz.trainer.attendance.registration",
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
        }

    @api.model
    def action_open_booking_authentication_wizard(self, vals):
        """Open booking authentication wizard before creating a booking"""
        try:
            wizard_context = {
                'default_trainer_id': vals.get('trainer_id'),
                'default_booking_data': vals,
            }

            # Convert timestamp to datetime (similar to am_wellness pattern)
            if 'start' in vals and vals['start'].get('ts'):
                start = datetime.datetime.fromtimestamp(vals['start']['ts'] / 1000, UTC)
                wizard_context['default_datetime_start'] = start

            if 'end' in vals and vals['end'].get('ts'):
                end = datetime.datetime.fromtimestamp(vals['end']['ts'] / 1000, UTC)
                wizard_context['default_datetime_end'] = end

            # Get the wizard view
            view = self.env.ref('am_personal_trainer.view_wiz_booking_authentication')

            # Return form view action with context only (no record creation)
            return {
                "type": "ir.actions.act_window",
                "name": "Authentication Required",
                "res_model": "wiz.booking.authentication",
                "view_mode": "form",
                "view_id": view.id,
                "views": [(view.id, "form")],
                "target": "new",
                "context": wizard_context,
            }
        except Exception as e:
            raise UserError(f"An error occurred during authentication: {str(e)}")

    @api.model
    def create_with_authentication(self, auth_data, booking_vals):
        """Create booking with authenticated employee"""
        booking_vals["created_by_employee_id"] = auth_data.get("employee_id")
        return self.create(booking_vals)

    def action_authenticate_edit(self):
        """Open edit authentication wizard - authentication required for all users"""
        self.ensure_one()
        
        # Always open authentication wizard - authentication required for everyone
        view = self.env.ref('am_personal_trainer.view_wiz_edit_authentication')
        return {
            "type": "ir.actions.act_window",
            "name": "Authentication Required",
            "res_model": "wiz.edit.authentication",
            "view_mode": "form",
            "view_id": view.id,
            "views": [(view.id, "form")],
            "target": "new",
            "context": {
                'default_booking_id': self.id,
            },
        }
