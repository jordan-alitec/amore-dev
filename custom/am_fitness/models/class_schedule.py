from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
from datetime import datetime, timedelta
import pytz
import logging

from .class_booking import _get_booking_date_for_package_validation

_logger = logging.getLogger(__name__)

WEEKDAYS = {
    0: 'Monday',
    1: 'Tuesday',
    2: 'Wednesday',
    3: 'Thursday',
    4: 'Friday',
    5: 'Saturday',
    6: 'Sunday'
}


class ClassSchedule(models.Model):
    _name = 'class.schedule'
    _description = 'Class Schedule'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    @api.model
    def _can_user_edit_class_schedule_structure(self, user=None):
        """Who may change class/studio/time/instructor/booking limit (edit wizard), not ACL for workflow writes."""
        user = user or self.env.user
        if not user:
            return False
        if user.id == SUPERUSER_ID:
            return True
        return user.has_group('am_view_access.cap_class_schedule_edit')

    @api.model
    def _can_user_book_class_schedule(self, user=None):
        return True

    name = fields.Char('Name', compute='_compute_name', store=True)
    master_schedule_id = fields.Many2one('master.schedule', 'Master Schedule', readonly=True)
    class_id = fields.Many2one('fitness.class', 'Class')
    start_datetime = fields.Datetime('Start Datetime')
    end_datetime = fields.Datetime('End Datetime')
    
    # Time selection fields for calendar restriction (10am-10pm)
    start_hour = fields.Selection([
        ('8', '8am'), ('9', '9am'), ('10', '10am'), ('11', '11am'), ('12', '12pm'), ('13', '1pm'),
        ('14', '2pm'), ('15', '3pm'), ('16', '4pm'), ('17', '5pm'),
        ('18', '6pm'), ('19', '7pm'), ('20', '8pm'), ('21', '9pm'), ('22', '10pm')
    ], string='Start Hour')
    
    start_minute = fields.Selection([
        ('0', '00'), ('15', '15'), ('30', '30'), ('45', '45')
    ], string='Start Minute', default='0')
    
    end_hour = fields.Selection([
        ('8', '8am'), ('9', '9am'),('10', '10am'), ('11', '11am'), ('12', '12pm'), ('13', '1pm'),
        ('14', '2pm'), ('15', '3pm'), ('16', '4pm'), ('17', '5pm'),
        ('18', '6pm'), ('19', '7pm'), ('20', '8pm'), ('21', '9pm'), ('22', '10pm')
    ], string='End Hour')
    
    end_minute = fields.Selection([
        ('0', '00'), ('15', '15'), ('30', '30'), ('45', '45')
    ], string='End Minute', default='0')
    instructor_id = fields.Many2one(
        'hr.employee',
        string='Instructor',
        domain=[('job_id.is_instructor', '=', True)],
    )
    replacement_instructor_id = fields.Many2one(
        'hr.employee',
        string='Substitute instructor',
        domain=[('job_id.is_instructor', '=', True)],
    )
    studio_id = fields.Many2one('branch.studio', 'Studio')
    standby_id = fields.Many2one('res.users', 'Standby')
    company_id = fields.Many2one('res.company', 'Branch', default=lambda self: self.env.company)
    state = fields.Selection([('new', 'Scheduled'),
                              ('registration', 'Open for Booking'),
                              ('completed', 'Completed'),
                              ('trainer_cancelled', 'Trainer Cancelled'),
                              ('cancelled', 'Cancelled')], string='Status', default='new')

    available = fields.Integer('Available', compute='_compute_available', store=True)

    booked_slot = fields.Integer('Booked Slot', compute='_compute_available',store=True)

    class_limit = fields.Integer('Class Limit', compute='_compute_class_limit', store=True, readonly=False)
    booking_limit = fields.Integer('Booking Limit', compute='_compute_class_limit', store=True, readonly=False)
    commission_type = fields.Selection([('basic', 'Basic - Normal'), ], 'Commission Type', required=True,
                                       default='basic')

    booking_required = fields.Boolean('Booking Required')
    is_free = fields.Boolean('Is Free')
    students_allowed_peak_hours = fields.Boolean('Students Allowed during Peak Hours')
    # Obsolete fields
    # peak_period = fields.Selection([('normal', 'Normal'), ], 'Peak Period', required=True, default='normal')
    class_period_type = fields.Selection([
        ('normal', 'Normal'),
        ('non_peak', 'Non Peak')
    ], string='Class Period Type', default='normal', help='Normal: Peak period class. Non Peak: Non-peak period class.')
    peak_periods = fields.Boolean('Peak Period')  # Deprecated: Use class_period_type instead

    is_online = fields.Boolean('Is Online Class', related='master_schedule_id.is_online', 
                             store=True, readonly=True, 
                             help='Indicates if this class is conducted online. Inherited from master schedule.')
    booking_ids = fields.One2many('class.booking', 'class_schedule_id', string='Bookings')
    booking_ids_active = fields.One2many(
        'class.booking', 'class_schedule_id', string='Bookings (excluding waiting list)',
        domain=[('state', '!=', 'waiting_list')],
    )
    booking_ids_waiting = fields.One2many(
        'class.booking', 'class_schedule_id', string='Waiting list bookings',
        domain=[('state', '=', 'waiting_list')],
    )
    show_cancelled_bookings = fields.Boolean(
        string='Show Cancelled Bookings',
        default=True,
        help='If enabled, the booking list includes cancelled/forfeited bookings.'
    )
    booking_ids_active_no_cancel = fields.One2many(
        'class.booking',
        'class_schedule_id',
        string='Bookings (Active Only)',
        domain=[('state', 'not in', ['waiting_list', 'cancelled', 'trainer_cancelled', 'forfeited'])],
    )
    color = fields.Char(string='Color', compute='_compute_color')
    instructor_checkin_time = fields.Datetime(
            string="Instructor Check In",
            related="instructor_attendance_id.check_in",
            store=True,
            readonly=False,
            tracking=True,
            inverse='_inverse_instructor_checkin_time',
        )
    instructor_name = fields.Char(string='Instructor Name', compute='compute_instructor_name')
    show_instructor_checkin_button = fields.Boolean(
        string='Show Instructor Check In',
        compute='_compute_show_instructor_checkin_button',
    )

    @api.depends('studio_id', 'studio_id.spot_max')
    def _compute_class_limit(self):
        for record in self:
            record.class_limit = record.studio_id.spot_max
            record.booking_limit = max(0, record.class_limit - 4)

    @api.constrains('booking_limit')
    def _check_booking_limit(self):
        for record in self:
            if record.booking_limit > record.class_limit:
                raise ValidationError('Booking limit cannot be greater than class limit')
            elif record.booking_limit < 0:
                raise ValidationError('Booking limit cannot be less than 0')

    @api.constrains('instructor_id', 'replacement_instructor_id')
    def _check_instructor_jobs(self):
        for record in self:
            for employee in record.instructor_id | record.replacement_instructor_id:
                if employee and not employee.job_id.is_instructor:
                    raise ValidationError('Instructor fields can only use employees with an instructor job.')

    def compute_instructor_name(self):
        for record in self:
            if record.replacement_instructor_id:
                record.instructor_name = record.replacement_instructor_id.name
            else:
                record.instructor_name = record.instructor_id.name

    @api.depends('start_datetime')
    def _compute_show_instructor_checkin_button(self):
        today = fields.Date.context_today(self)
        for record in self:

            if not record.start_datetime or not record.instructor_checkin_time:
                record.show_instructor_checkin_button = False
                continue
            local_start = fields.Datetime.context_timestamp(record, record.start_datetime)
            record.show_instructor_checkin_button = local_start.date() <= today

    def _inverse_instructor_checkin_time(self):
        for record in self:
            if record.instructor_attendance_id:
                record.instructor_attendance_id.check_in = record.instructor_checkin_time

    instructor_attendance_id = fields.Many2one('fitness.instructor.attendance', string='Instructor Attendance', ondelete="Set Null")

    @api.onchange('start_hour')
    def _onchange_start_hour(self):
        """Auto-populate end hour as start hour + 1"""
        if self.start_hour:
            start_hour_int = int(self.start_hour)
            end_hour_int = start_hour_int + 1
            # Handle hour overflow (22 -> 23, but we cap at 22)
            if end_hour_int > 22:
                end_hour_int = 22
            self.end_hour = str(end_hour_int)

    @api.onchange('start_minute')
    def _onchange_start_minute(self):
        """Auto-populate end minute same as start minute"""
        if self.start_minute:
            self.end_minute = self.start_minute

    @api.depends('class_id.name', 'start_datetime')
    def _compute_name(self):
        sg_tz = pytz.timezone('Asia/Singapore')

        for record in self:
            if record.class_id and record.start_datetime:
                start_utc = pytz.UTC.localize(
                    record.start_datetime) if record.start_datetime.tzinfo is None else record.start_datetime
                start_sg = start_utc.astimezone(sg_tz)

                weekday = WEEKDAYS.get(start_sg.weekday())
                formatted_date = start_sg.strftime('%d %b %Y')
                formatted_time = start_sg.strftime('%I:%M%p').lower().lstrip('0')
                class_name = record.class_id.name.title()
                record.name = f"{formatted_date} || {weekday} || {formatted_time} || {class_name}"
            else:
                record.name = False

    @api.model
    def _refresh_stored_schedule_names(self):
        """Refresh stored display names after formatter changes."""
        schedules = self.search([])
        schedules._compute_name()
        return True

    def button_book_class(self):
        """Book class for a partner"""
        self.ensure_one()
        if not self._can_user_book_class_schedule():
            raise AccessError('You are not authorised to create a class booking.')
        if self.state != 'registration':
            raise UserError('New booking is only allowed while the class schedule is open for booking.')

        is_waiting_list = self.available <= 0
        wiz_id = self.env['wiz.book.class'].create({'class_schedule_id': self.id, 'is_waiting_list': is_waiting_list})
        return {
            'name': 'Book Class',
            'type': 'ir.actions.act_window',
            'res_model': 'wiz.book.class',
            'res_id': wiz_id.id,
            'view_mode': 'form',
            'view_type': 'form',
            'target': 'new',
        }

    def _has_available_slots(self):
        """Return True if another mobile-app booking may be confirmed (booked / show up).

        Waiting-list rows do not consume the mobile booking quota—only confirmed mobile
        bookings do. This matches API behaviour and waiting-list promotion after a cancel.
        """
        self.ensure_one()
        confirmed_mobile = self.booking_ids.filtered(
            lambda r: r.from_mobile_app and r.state in ['booked', 'show_up']
        )
        return len(confirmed_mobile) < self.booking_limit

    def _is_overbooking_limit(self):
        """Return True if booking limit has been reached or exceeded."""
        self.ensure_one()
        return not self._has_available_slots()


    def book_class(self, partner_id, is_waiting_list, select_spot=False):
        """Create a booking for a partner"""
        self.ensure_one()

        state = 'waiting_list' if is_waiting_list else 'booked'

        # Create a class booking, and that the member does not have any other booking
        booking_id = self.env['class.booking'].create({
            'partner_id': partner_id.id,
            'class_schedule_id': self.id,
            'state': state,
            'company_id': self.company_id.id,
        })

        # Check if there is a valid package for the member
        booking_date = _get_booking_date_for_package_validation(self.start_datetime)
        # Enforce peak-period rule: when this schedule is class_period_type='normal',
        # member must have a fitness package with class_period_type='normal'.
        is_peak_period = self.class_period_type == 'normal'
        valid_exist = partner_id.has_valid_gym_package(
            booking_date=booking_date,
            peak_periods=is_peak_period,
            company_id=self.company_id.id,
            include_waiting_list=True,
        )
        if not valid_exist:
            suspension_message = partner_id._get_fitness_suspension_booking_block_message(booking_date)
            if suspension_message:
                raise UserError(suspension_message)
            raise UserError('No valid package found for this member.')
      

        # Call the wizard to select a spot
        if is_waiting_list or not select_spot:
            return True

        spot_lst = self.available_spot()
        if spot_lst:
            spot_txt = ', '.join(map(str, spot_lst))
        else:
            spot_txt = '0'

        vals = {
            'class_booking_id': booking_id.id,
        }
        wiz_id = self.env['wiz.select.spot'].create(vals)
        return {
            'name': 'Select Spot',
            'type': 'ir.actions.act_window',
            'res_model': 'wiz.select.spot',
            'res_id': wiz_id.id,
            'view_mode': 'form',
            'view_type': 'form',
            'context':{
                'default_available_spot': spot_txt,
            },
            'target': 'new',
        }

    def available_spot(self):
        """
        Get available spots for the class schedule.
        """
        self.ensure_one()
        studio_id = self.studio_id
        if not studio_id:
            return []
        spot_max = studio_id.spot_max
        booked_spot_lst = self.booking_ids.filtered(lambda r: r.state in ['booked', 'show_up', 'attended']).mapped('spot')
        lst = [i for i in range(1, spot_max + 1) if i not in booked_spot_lst]
        return lst

    @api.model
    def _cron_open_upcoming_class_schedules(self):
        """
        Open schedules 7 days before start (move 'new' -> 'registration').
        If there is any issues on schedule, it will be skipped and continue to the next schedule.
        """
        
        now = fields.Datetime.now()
        window_start = (now).replace(second=0, microsecond=0)
        window_end = (now + timedelta(days=8)).replace(second=0, microsecond=0)

        domain = [
            ('state', '=', 'new'),
            ('start_datetime', '>=', window_start),
            ('start_datetime', '<', window_end),
        ]
        schedules = self.search(domain)
        for schedule in schedules:
            try:    
                schedule.button_open()
            except:
                _logger.warning('Error opening schedule %s', schedule.id)
                continue

    def button_open(self):
        self.ensure_one()
        if self.state == 'new':
            self.state = 'registration'

    def button_edit_schedule(self):
        """Open wizard to edit schedule with authentication"""
        self.ensure_one()
        # Do not allow editing for completed/cancelled classes or classes that have already started
        if self.state in ['completed', 'cancelled', 'trainer_cancelled']:
            raise UserError('You cannot edit a class that is completed or cancelled.')

        now = fields.Datetime.now()
        if self.start_datetime and self.start_datetime <= now:
            raise UserError('You cannot edit a class that has already started.')

        view = self.env.ref('am_fitness.view_wiz_class_schedule_edit_authenticate')
        ctx = {
            'default_class_schedule_id': self.id,
        }
        return {
            'type': 'ir.actions.act_window',
            'name': 'Edit Class Schedule',
            'res_model': 'wiz.class.schedule.edit.authenticate',
            'view_mode': 'form',
            'views': [(view.id, 'form')],
            'view_id': view.id,
            'target': 'new',
            'context': ctx,
        }

    def _action_mark_class_complete(self):
        for schedule in self:
            to_reg_ids = schedule.booking_ids.filtered(lambda r: r.state in ['show_up'])
            schedule.state = 'completed'
            schedule.instructor_checkin_time = fields.Datetime.now()

            for rec in to_reg_ids:
                rec.set_attended()

    def button_instructor_registration(self):
        """
        Registration of the class schedule by the instructor.
        """
        self.ensure_one()
        if self.state not in ['registration','completed']:
            raise UserError('Instructor check-in is only allowed while the class schedule is open for booking.')

        if self.start_datetime:
            today = fields.Date.context_today(self)
            local_start = fields.Datetime.context_timestamp(self, self.start_datetime)
            if local_start.date() > today:
                raise UserError('Instructor check-in is only allowed on or after the class.')

        expected_instructor = self.replacement_instructor_id or self.instructor_id
        if not expected_instructor:
            raise UserError('No instructor assigned to this schedule')

        view = self.env.ref('am_fitness.view_wiz_trainer_registration_authenticate')
        ctx = {
            'default_class_schedule_id': self.id,
            'default_expected_employee_id': expected_instructor.id,
            'default_expected_instructor_display': expected_instructor.sudo().display_name,
            # Auto-fill badge from the expected instructor's Staff ID (barcode)
            'default_badge': expected_instructor.barcode or False,
            'complete_schedule': True,
        }
        return {
            'type': 'ir.actions.act_window',
            'name': 'Instructor Check In',
            'res_model': 'wiz.instructor.registration.authenticate',
            'view_mode': 'form',
            'views': [(view.id, 'form')],
            'view_id': view.id,
            'target': 'new',
            'context': ctx,
        }

    def _create_instructor_attendance(self, employee=False):
        self.ensure_one()
        attendance_id = self.env['fitness.instructor.attendance'].with_context({}).create({
            'employee_id': employee.id,
            'check_in': fields.Datetime.now(),
            
        }).id
        self.instructor_attendance_id = attendance_id
        


    def button_trainer_cancel(self):
        """
        Cancellation of the class schedule by the trainer.
        """
        self.ensure_one()
        if self.state == 'registration':
            to_cancel_ids = self.booking_ids.filtered(lambda r: r.state in ['booked', 'waiting_list', 'show_up'])
            to_cancel_ids.write({'state': 'trainer_cancelled'})
            self.state = 'trainer_cancelled'

            # Log trainer cancellation time in chatter for audit trail
            cancel_time = fields.Datetime.now()
            message = (
                "Class cancelled by trainer at %s."
                % fields.Datetime.to_string(cancel_time)
            )
            self.message_post(body=message)

    def button_cancel(self):
        self.ensure_one()
        view = self.env.ref('am_fitness.view_wiz_class_cancel_with_extension_form')
        ctx = {
            'default_class_schedule_id': self.id,
        }
        return {
            'type': 'ir.actions.act_window',
            'name': 'Cancel Class',
            'res_model': 'wiz.class.cancel.with.extension',
            'view_mode': 'form',
            'views': [(view.id, 'form')],
            'view_id': view.id,
            'target': 'new',
            'context': ctx,
        }

    def _cancel_class(self, reason, extension=False):
        '''
        Cancel a class schedule with package extensions.
        - Cancel the class schedule
        - Cancel the active bookings
        - Create another package extension if create_extension is True
        - Cancel the package usage
        '''
        self.ensure_one()
        # Cancel schedule and active bookings
        self.state = 'cancelled'
        active_bookings = self.booking_ids.filtered(lambda b: b.state in ['booked', 'waiting_list', 'show_up', 'attended'])
        active_bookings.write({'state': 'cancelled'})

        # Log branch/manager cancellation time and reason in chatter
        cancel_time = fields.Datetime.now()
        base_msg = "Class cancelled at %s." % fields.Datetime.to_string(cancel_time)
        if reason:
            base_msg += " Reason: %s" % reason
        self.message_post(body=base_msg)

        attended_bookings = self.booking_ids
        for booking in attended_bookings:
            # Use a savepoint per booking so a failure in one does not abort the whole transaction
            try:
            
                # with self.env.cr.savepoint():
                service_package = booking.service_package_id

                usage = booking.package_usage_id
                if usage and hasattr(usage, 'button_cancel'):
                    usage.button_cancel()
                    booking.package_usage_id = False

                if service_package and getattr(service_package, 'qty', 0) and service_package.qty > 5000 and hasattr(service_package, 'penalty_day'):
                    if service_package.penalty_day and service_package.penalty_day > 0:
                        service_package.penalty_day -= 1

                if extension:
              
                    if not service_package:
                        service_package_json = booking.partner_id.get_single_gym_package(
                            booking_date=_get_booking_date_for_package_validation(booking.class_start_datetime),
                            peak_periods=booking.class_schedule_id.class_period_type == 'normal',
                            company_id=booking.company_id.id,
                        )
                        pkg_id = service_package_json and service_package_json.get('id')
                        service_package = self.env['service.package'].browse(pkg_id) if pkg_id else self.env['service.package']

                    if service_package:
                       
                        booking.service_package_id = service_package.id
                        self.env['package.extension'].create_booking_cancellation_extension(booking.id, 1, 'day', reason)
            except Exception:
                _logger.exception('Failed to cancel/extension for booking %s', booking.id)

    def button_reset(self):
        if self.state in ['cancelled', 'trainer_cancelled']:
            self.state = 'new'
        if self.state == 'completed' and self.env.user.has_group('base.group_system'):
            self.state = 'new'

    @api.depends('class_limit', 'booking_ids.state', 'state')
    def _compute_available(self):
        to_set_zero_ids = self.filtered(lambda r: r.state in ['new', 'cancelled', 'trainer_cancelled'])
        other_ids = self - to_set_zero_ids
        to_set_zero_ids.available = 0

        for record in other_ids:
            booking_count = len(record.booking_ids.filtered(lambda r: r.state in ['booked', 'show_up', 'attended']))
            record.available = record.class_limit - booking_count
            record.booked_slot = booking_count

    def _first_waiting_booking(self, from_mobile_app=False):
        """First waiting booking, same order as class.booking _compute_index (create_date, id)."""
        self.ensure_one()
        waiting_list = self.booking_ids.filtered(
            lambda r: r.state == 'waiting_list'
            and ((r.from_mobile_app == from_mobile_app) if not from_mobile_app else True)
        )
        if not waiting_list:
            return self.env['class.booking']
        return waiting_list.sorted(key=lambda r: (r.create_date, r.id))[:1]

    def next_waiting_list(self, from_mobile_app=False):
        """
        Promote the next waiting-list booking to booked when class capacity and the
        mobile booking limit allow it.
        """
        self.ensure_one()
        next_booking = self._first_waiting_booking(from_mobile_app=from_mobile_app)
        if not next_booking:
            return
        if self.available <= 0:
            return
        if next_booking.from_mobile_app and not self._has_available_slots():
            return
        next_booking.state = 'booked'

    @api.model
    def _cron_auto_assign_spots(self):
        """
        Auto-assign spots 1 hour before class start for bookings without a spot.
        Strategy: assign lowest available spot numbers.
        """
        now = fields.Datetime.now()
        window_start = now
        window_end = window_start + timedelta(hours=1)

        # Find schedules starting in about 1 hour
        schedule_domain = [
            ('start_datetime', '>=', window_start.replace(second=0, microsecond=0)),
            ('start_datetime', '<', window_end.replace(second=0, microsecond=0)),
            ('state', 'in', ['registration', 'completed', 'trainer_cancelled', 'cancelled'])
        ]
        schedules = self.search(schedule_domain)

        for schedule in schedules:
            if not schedule.studio_id:
                continue

            spot_max = schedule.studio_id.spot_max
            if not spot_max:
                continue

            # Collect used spots across active bookings
            used_spots = set(schedule.booking_ids.filtered(lambda b: b.state in ['booked', 'show_up', 'attended'] and b.spot).mapped('spot'))
            available_spots = [i for i in range(1, spot_max + 1) if i not in used_spots]
            if not available_spots:
                continue

            # Assign to booked bookings without spot, earliest first
            candidates = schedule.booking_ids.filtered(lambda b: b.state in ['booked'] and not b.spot).sorted(key=lambda b: b.create_date)
            for booking in candidates:
                if not available_spots:
                    break
                booking.spot = available_spots.pop(0)

    @api.depends('state', 'available', 'start_datetime', 'end_datetime')
    def _compute_color(self):
        """Map schedule status to calendar color.
            1. Future - Grey (#9E9E9E)
        2. Cancel - Red (#f98f90)
        3. Open for Booking - Green (#bddab3)
        4. Full - Orange (#dea520)
        5. Complete - Blue (#95abf0)
        """
        now_utc = fields.Datetime.now()
        for record in self:
            color = '#9E9E9E'  # default: Future
            # Cancelled states
            if record.state in ('cancelled', 'trainer_cancelled'):
                color = '#f98f90'
            # Completed
            elif record.state == 'completed':
                color = '#95abf0'
            else:

                if record.available and record.available > 0:
                    color = '#bddab3'  # Open for Booking
                elif record.available == 0 and record.class_limit and record.state != 'new':
                    color = '#dea520'  # Full
                else:
                    color = '#9E9E9E'  # Future default

            record.color = color

    @api.constrains('start_datetime', 'end_datetime', 'studio_id', 'instructor_id', 'replacement_instructor_id', 'company_id')
    def _check_time_conflicts(self):
        
        '''
        This constraint checks for time conflicts in class schedules.
        It ensures that:
        - The end datetime is after the start datetime
        - The schedule is not cancelled or trainer cancelled
        - There is no overlap in time with other schedules in the same company
        - There is no conflict with the studio
        - There is no conflict with the instructor (main instructor when no replacement is set)
        - There is no conflict with the replacement instructor (when replacement is assigned)
        - When replacement instructor is assigned, the main instructor's time slot is released
        - There is no conflict with the standby
        - There is no conflict with the instructor checkin time
        - There is no conflict with the instructor checkout time
        '''
        # return
        for rec in self:
           
            if not rec.start_datetime or not rec.end_datetime:
                continue
            if rec.end_datetime <= rec.start_datetime:
                raise ValidationError('End Datetime must be after Start Datetime')

            # Only check conflicts for non-cancelled schedules
            if rec.state in ['cancelled', 'trainer_cancelled']:
                continue

            # Base overlap domain in same company and overlapping time window
            overlap_domain = [
                ('id', '!=', rec.id),
                ('company_id', '=', rec.company_id.id),
                ('state', 'not in', ['cancelled', 'trainer_cancelled']),
                ('start_datetime', '<', rec.end_datetime),
                ('end_datetime', '>', rec.start_datetime),
            ]

            # Studio conflict
            if rec.studio_id:
                domain = overlap_domain + [('studio_id', '=', rec.studio_id.id)]
                if self.search_count(domain):
                    raise ValidationError('Time conflict: This studio is occupied during the selected period.')

            # Instructor conflict checking
            # When replacement_instructor_id is set, only check conflicts for the replacement instructor
            # When replacement_instructor_id is not set, check conflicts for the main instructor
            if rec.replacement_instructor_id:
                # Check if replacement instructor has conflicts
                # Exclude schedules where the instructor is main instructor but has replacement assigned
                domain = overlap_domain + [
                    '|',
                    # Instructor is main instructor AND has no replacement
                    '&', ('instructor_id', '=', rec.replacement_instructor_id.id), ('replacement_instructor_id', '=', False),
                    # OR instructor is replacement instructor
                    ('replacement_instructor_id', '=', rec.replacement_instructor_id.id)
                ]
                if self.search_count(domain):
                    raise ValidationError('Time conflict: The replacement instructor has another class during the selected period.')
            elif rec.instructor_id:
                # Check if main instructor has conflicts (only when no replacement instructor is set)
                # Exclude schedules where the instructor is main instructor but has replacement assigned
                domain = overlap_domain + [
                    '|',
                    # Instructor is main instructor AND has no replacement
                    '&', ('instructor_id', '=', rec.instructor_id.id), ('replacement_instructor_id', '=', False),
                    # OR instructor is replacement instructor
                    ('replacement_instructor_id', '=', rec.instructor_id.id)
                ]
                if self.search_count(domain):
                    raise ValidationError('Time conflict: This instructor has another class during the selected period.')
