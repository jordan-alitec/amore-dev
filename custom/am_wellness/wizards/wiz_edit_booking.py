from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging
from datetime import datetime, timedelta
from pytz import UTC
import pytz

_logger = logging.getLogger(__name__)


class WizEditBooking(models.TransientModel):
    _name = 'wiz.edit.booking'
    _description = 'Edit/Create Booking'

    booking_id = fields.Many2one('service.booking', 'Booking')
    datetime_start = fields.Datetime('Start Time')
    datetime_end = fields.Datetime('End Time')
    therapist_id = fields.Many2one('hr.employee', string='Therapist')
    employee_id = fields.Many2one('hr.employee', 'Current User')

    booking_date = fields.Date('Booking Date')
    start_hour = fields.Selection([
        ('10', '10am'), ('11', '11am'), ('12', '12pm'), ('13', '1pm'),
        ('14', '2pm'), ('15', '3pm'), ('16', '4pm'), ('17', '5pm'),
        ('18', '6pm'), ('19', '7pm'), ('20', '8pm'), ('21', '9pm'), ('22', '10pm')
    ], string='Start Hour')

    start_minute = fields.Selection([
        ('0', '00'), ('15', '15'), ('30', '30'), ('45', '45')
    ], string='Start Minute', default='0')

    end_hour = fields.Selection([
        ('10', '10am'), ('11', '11am'), ('12', '12pm'), ('13', '1pm'),
        ('14', '2pm'), ('15', '3pm'), ('16', '4pm'), ('17', '5pm'),
        ('18', '6pm'), ('19', '7pm'), ('20', '8pm'), ('21', '9pm'), ('22', '10pm')
    ], string='End Hour')

    end_minute = fields.Selection([
        ('0', '00'), ('15', '15'), ('30', '30'), ('45', '45')
    ], string='End Minute', default='0')

    # booking_time_start = fields.Float('Booking Time Start')
    # booking_time_end = fields.Float('Booking Time End')
    # am_pm_start = fields.Selection([('am', 'AM'), ('pm', 'PM')], 'AM/PM Start', default='am')
    # am_pm_end = fields.Selection([('am', 'AM'), ('pm', 'PM')], 'AM/PM End', default='am')

    partner_id = fields.Many2one('res.partner', 'Customer')
    couple_room = fields.Boolean('Couple Room')
    request_therapist = fields.Boolean('Request Therapist')
    recommend = fields.Boolean('Recommend')
    steambath = fields.Boolean('Steambath')
    hydrobath = fields.Boolean('Hydrobath')
    remark = fields.Text('Remark')
    friend = fields.Text('Friends')
    equipment_ids = fields.Many2many('wellness.equipment', string='Equipments')
    category_id = fields.Many2one('product.activity.type', 'Category')
    log_history = fields.Text('Log History', compute='_compute_log_history')
    follow_up_id = fields.Many2one('hr.employee', 'Follow Up')

    mobile_app_booking = fields.Boolean('Mobile App Booking')

    def verify_mandatory_fields(self, target_state=False):
        self.ensure_one()
        if not self.employee_id.user_id:
            raise UserError('This employee does not have an associated user account.')

        if not self.partner_id:
            raise UserError('Please select a customer.')

        if not self.datetime_start or not self.datetime_end:
            raise UserError('Both start and end time must be set')

        if self.datetime_end < self.datetime_start:
            raise UserError('End time must be AFTER start time')

        self.env['service.booking']._validate_member_booking_rules(
            partner=self.partner_id,
            datetime_start=self.datetime_start,
            exclude_id=self.booking_id.id if self.booking_id else False,
            mobile_app_booking=self.mobile_app_booking,
            category_id=self.category_id,
            target_state=target_state or (self.booking_id.state if self.booking_id else False),
        )

        current_package = self.partner_id._get_current_wellness_service_package(self.booking_date or fields.Date.context_today(self))
     

        if self.mobile_app_booking and not self.booking_id and current_package and not self.partner_id._wellness_package_allows_booking_category(
            self.category_id,
            booking_date=self.booking_date or fields.Date.context_today(self),
        ):
            raise ValidationError(
                "No valid package found. Kindly contact the front desk for further assistance"
            )

    def _prepare_booking_vals(self):
        self.ensure_one()
        therapist_company_id = self.therapist_id.company_id.id if self.therapist_id and self.therapist_id.company_id else self.env.company.id
        booking_data = {
            'datetime_start': self.datetime_start,
            'datetime_end': self.datetime_end,
            'therapist_id': self.therapist_id.id,
            'employee_id': self.employee_id.id,
            'company_id': therapist_company_id,
            'booking_date': self.booking_date,
            'is_password_verified': True,
            'couple_room': self.couple_room,
            'partner_id': self.partner_id.id,
            'request_therapist': self.request_therapist,
            'recommend': self.recommend,
            'steambath': self.steambath,
            'hydrobath': self.hydrobath,
            'remark': self.remark,
            'friend': self.friend,
            'mobile_app_booking': self.mobile_app_booking,
            'equipment_ids': [(6, 0, self.equipment_ids.ids)],
            'category_id': self.category_id.id,
            'follow_up_id': self.follow_up_id.id,
            'start_hour': self.start_hour,
            'start_minute': self.start_minute,
            'end_hour': self.end_hour,
            'end_minute': self.end_minute,
        }

        return booking_data

    def _post_action_message(self, booking_id, message):
        self.ensure_one()
        odoobot = self.env.ref('base.user_root')

        booking_id.with_user(odoobot).message_post(
            body="Employee: %s has authenticated" % self.employee_id.user_id.name,
            message_type='notification',
            subtype_xmlid='mail.mt_note',
        )

        booking_id.with_user(odoobot).message_post(
            body=message,
            message_type='notification',
            subtype_xmlid='mail.mt_note',
        )

    def confirm_modify(self):
        self.ensure_one()
        if not self.booking_id:
            raise UserError('No booking to modify')
        odoobot = self.env.ref('base.user_root')
        self.verify_mandatory_fields()

        existing_booking_id = self.booking_id
        booking_data = self._prepare_booking_vals()
        existing_booking_id.with_user(odoobot).write(booking_data)

        message = "Service Booking Updated"
        self._post_action_message(existing_booking_id, message)
        return {'type': 'ir.actions.act_window_close'}

    def create_booking(self, confirmed=False):
        self.ensure_one()
        odoobot = self.env.ref('base.user_root')
        target_state = confirmed and 'confirmed' or 'pending'
        if not confirmed and self.mobile_app_booking:
            should_waitlist = self.env['service.booking']._should_waitlist_mobile_monthly_overflow(
                self.partner_id,
                self.datetime_start,
            )
            if should_waitlist:
                return self.create_waiting()

        self.verify_mandatory_fields(target_state=target_state)

        booking_data = self._prepare_booking_vals()
        booking_data['state'] = target_state
        new_booking_id = self.env['service.booking'].with_user(odoobot).create(booking_data)

        message = "Service Booking Created"
        self._post_action_message(new_booking_id, message)
        return {'type': 'ir.actions.act_window_close'}

    def create_waiting(self):
        self.ensure_one()
        odoobot = self.env.ref('base.user_root')
        self.verify_mandatory_fields(target_state='waiting_list')

        booking_data = self._prepare_booking_vals()
        booking_data['state'] = 'waiting_list'
        new_booking_id = self.env['service.booking'].with_user(odoobot).create(booking_data)

        message = "Service Booking Created In Waiting List"
        self._post_action_message(new_booking_id, message)
        return {'type': 'ir.actions.act_window_close'}

    def create_confirmed(self):
        """Create a confirmed booking"""
        self.ensure_one()
        return self.create_booking(confirmed=True)


    @api.model
    def get_datetime(self, date_str, hour_str, minute_str):
        hours = int(hour_str)
        minutes = int(minute_str)

        time_str = f"{hours:02d}:{minutes:02d}:00"
        datetime_str = f"{date_str} {time_str}"
        local_dt = datetime.strptime(datetime_str, "%Y-%m-%d %H:%M:%S")

        user_tz = pytz.timezone(self.env.user.tz or 'UTC')
        local_dt = user_tz.localize(local_dt)
        utc_dt = local_dt.astimezone(pytz.UTC)

        return utc_dt.replace(tzinfo=None)

    @api.onchange('start_hour', 'start_minute', 'end_hour', 'end_minute', 'booking_date')
    def _onchange_booking_time(self):
        if not all([self.start_hour, self.start_minute, self.end_hour, self.end_minute, self.booking_date]):
            return

        date_str = self.booking_date.strftime('%Y-%m-%d')
        datetime_start = self.get_datetime(date_str, self.start_hour, self.start_minute)
        datetime_end = self.get_datetime(date_str, self.end_hour, self.end_minute)

        self.datetime_start = datetime_start
        self.datetime_end = datetime_end

    @api.depends('booking_id')
    def _compute_log_history(self):
        for record in self:
            if record.booking_id:
                record.log_history = record.booking_id.sudo().get_log_history()
            else:
                record.log_history = ''

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if res.get('booking_id'):
            booking = self.env['service.booking'].browse(res['booking_id'])
            res['log_history'] = booking.get_log_history()
        return res
