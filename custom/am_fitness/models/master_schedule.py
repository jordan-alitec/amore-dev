from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
from datetime import datetime, timedelta
import pytz
import logging

_logger = logging.getLogger(__name__)
tz = 8


class MasterSchedule(models.Model):
    _name = 'master.schedule'
    _description = 'Master Schedule'

    name = fields.Char('Name', required=True)
    company_id = fields.Many2one('res.company', 'Branch', default=lambda self: self.env.company)

    day = fields.Selection([('day_1', 'Monday'),
                            ('day_2', 'Tuesday'),
                            ('day_3', 'Wednesday'),
                            ('day_4', 'Thursday'),
                            ('day_5', 'Friday'),
                            ('day_6', 'Saturday'),
                            ('day_7', 'Sunday')], 'Day', required=True)
    start_hour = fields.Selection([
        ('8', '8am'), ('9', '9am'),('10', '10am'), ('11', '11am'), ('12', '12pm'), ('13', '1pm'),
        ('14', '2pm'), ('15', '3pm'), ('16', '4pm'), ('17', '5pm'),
        ('18', '6pm'), ('19', '7pm'), ('20', '8pm'), ('21', '9pm'), ('22', '10pm')
    ], string='Start Hour', required=True)

    start_minute = fields.Selection([
        ('0', '00'), ('15', '15'), ('30', '30'), ('45', '45')
    ], string='Start Minute', default='0')

    end_hour = fields.Selection([
        ('8', '8am'), ('9', '9am'),('10', '10am'), ('11', '11am'), ('12', '12pm'), ('13', '1pm'),
        ('14', '2pm'), ('15', '3pm'), ('16', '4pm'), ('17', '5pm'),
        ('18', '6pm'), ('19', '7pm'), ('20', '8pm'), ('21', '9pm'), ('22', '10pm')
    ], string='End Hour', required=True)

    end_minute = fields.Selection([
        ('0', '00'), ('15', '15'), ('30', '30'), ('45', '45')
    ], string='End Minute', default='0')

    start_time_display = fields.Char(string='Start Time', compute='_compute_formatted_times', store=True)
    end_time_display = fields.Char(string='End Time', compute='_compute_formatted_times', store=True)

    studio_id = fields.Many2one('branch.studio', 'Studio')

    class_id = fields.Many2one('fitness.class', 'Class')

    period_from = fields.Date('Period From', required=True)
    period_to = fields.Date('Period To')
    instructor_id = fields.Many2one('hr.employee', 'Instructor', domain=[('job_id.is_instructor', '=', True)])
    commission_type = fields.Selection([('basic', 'Basic - Normal'),], 'Commission Type', required=True, default='basic')

    class_limit = fields.Integer('Class Limit', compute='_compute_class_limit', store=True, readonly=False)
    booking_limit = fields.Integer('Booking Limit', compute='_compute_class_limit', store=True, readonly=False)

    # Obsolete fields
    # peak_period = fields.Selection([('normal', 'Normal'),], 'Peak Period', required=True, default='normal')
    class_period_type = fields.Selection([
        ('normal', 'Normal'),
        ('non_peak', 'Non Peak')
    ], string='Class Period Type', default='normal', help='Normal: Peak period class. Non Peak: Non-peak period class.')
    peak_periods = fields.Boolean('Peak Period', default=True)  # Deprecated: Use class_period_type instead
    
    is_free = fields.Boolean('Is Free')
    active = fields.Boolean('Active', default=True)
    booking_required = fields.Boolean('Booking Required')
    students_allowed_peak_hours = fields.Boolean('Students Allowed during Peak Hours')
    is_online = fields.Boolean('Is Online Class', default=False, 
                             help='Check this if the class is conducted online. For online classes, all members will be automatically marked as checked in during the no-show scheduler.')

    @api.depends('studio_id')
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

    @api.constrains('instructor_id')
    def _check_instructor_job(self):
        for record in self:
            if record.instructor_id and not record.instructor_id.job_id.is_instructor:
                raise ValidationError('Instructor can only use employees with an instructor job.')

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

    @api.depends('start_hour', 'start_minute', 'end_hour', 'end_minute')
    def _compute_formatted_times(self):
        for record in self:
            if record.start_hour and record.start_minute:
                hour = int(record.start_hour)
                period = 'AM' if hour < 12 else 'PM'
                if hour > 12:
                    hour -= 12
                elif hour == 0:
                    hour = 12

                record.start_time_display = f"{hour}:{record.start_minute.zfill(2)} {period}"
            else:
                record.start_time_display = False

            if record.end_hour and record.end_minute:
                hour = int(record.end_hour)
                period = 'AM' if hour < 12 else 'PM'
                if hour > 12:
                    hour -= 12
                elif hour == 0:
                    hour = 12

                record.end_time_display = f"{hour}:{record.end_minute.zfill(2)} {period}"
            else:
                record.end_time_display = False

    @api.model
    def _cron_generate_class_schedule(self):
        # Generate class schedules for exactly today + 30 days
        sg_tz = pytz.timezone('Asia/Singapore')
        today = fields.Date.today()
        target_date = today + timedelta(days=30)
        created_count = 0

        target_weekday = target_date.weekday()  # 0 = Monday
        target_day = f'day_{target_weekday + 1}'  # Assuming day_1 = Monday, day_7 = Sunday

        domain = [
            ('day', '=', target_day),
            ('period_from', '<=', target_date),
            '|',
            ('period_to', '>=', target_date),
            ('period_to', '=', False)
        ]

        master_schedules = self.sudo().search(domain)

        for master in master_schedules:
            if not master.start_time_display or not master.end_time_display:
                continue

            # Evaluate public holiday operating hours for this date/company
            closed_full_day, open_from, open_to = self.env['public.holiday'].get_operating_window(
                target_date, master.company_id.id
            )
            if closed_full_day:
                # Skip generation entirely
                continue

            try:
                # Combine date and time (naive)
                start_naive = datetime.combine(
                    target_date,
                    datetime.strptime(f"{master.start_hour}:{master.start_minute}", "%H:%M").time()
                )
                end_naive = datetime.combine(
                    target_date,
                    datetime.strptime(f"{master.end_hour}:{master.end_minute}", "%H:%M").time()
                )

                # Localize to SG timezone and convert to UTC
                start_sg = sg_tz.localize(start_naive)
                end_sg = sg_tz.localize(end_naive)
                start_utc = start_sg.astimezone(pytz.UTC)
                end_utc = end_sg.astimezone(pytz.UTC)

                # If there are custom operating hours on holiday, ensure class fits inside window
                if open_from is not None and open_to is not None:
                    class_start_float = int(master.start_hour) + (int(master.start_minute) / 60.0)
                    class_end_float = int(master.end_hour) + (int(master.end_minute) / 60.0)
                    if class_start_float < open_from or class_end_float > open_to:
                        # Class is outside allowed operating hours → skip
                        continue

                # Check if class already exists
                existing_schedule = self.env['class.schedule'].sudo().search([
                    ('class_id', '=', master.class_id.id),
                    ('start_datetime', '=', start_utc.replace(tzinfo=None)),
                    ('studio_id', '=', master.studio_id.id),
                    ('company_id', '=', master.company_id.id),
                    ('master_schedule_id', '=', master.id)
                ], limit=1)

                if not existing_schedule:
                    vals = {
                        'class_id': master.class_id.id,
                        'start_datetime': start_utc.replace(tzinfo=None),
                        'end_datetime': end_utc.replace(tzinfo=None),
                        'instructor_id': master.instructor_id.id,
                        'studio_id': master.studio_id.id,
                        'company_id': master.company_id.id,
                        'class_limit': master.class_limit,
                        'booking_limit': master.booking_limit,
                        'commission_type': master.commission_type,
                        'booking_required': master.booking_required,
                        'is_free': master.is_free,
                        'students_allowed_peak_hours': master.students_allowed_peak_hours,
                        'class_period_type': master.class_period_type,
                        'master_schedule_id': master.id,
                    }
                    self.env['class.schedule'].sudo().create(vals)
                    created_count += 1

            except Exception as e:
                _logger.error(
                    f"Error creating schedule for master schedule {master.name} on {target_date}: {str(e)}")
                continue

        _logger.info(f"Generated {created_count} class schedules for {target_date}.")
