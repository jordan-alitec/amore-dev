from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging
from datetime import datetime, timedelta
from pytz import timezone, UTC



_logger = logging.getLogger(__name__)


class WizEditBooking(models.TransientModel):
    _name = 'wiz.edit.timeslot'
    _description = 'Edit/Create Timeslot'

    trainer_id = fields.Many2one('hr.employee', string='Trainer', domain="[('trainer_booking','=',True)]", required=False)

    timeslot_slice_list = fields.One2many('wiz.edit.timeslot.details','timeslot_id', string="Time Slot Details")

    timeslot_start_date = fields.Date('Timeslot Start Date', default=lambda self: fields.Datetime.now())
    timeslot_end_date = fields.Date('Timeslot End Date', default=lambda self: fields.Datetime.now())
    start_hour = fields.Selection([
        ('10', '10am'), ('11', '11am'), ('12', '12pm'), ('13', '1pm'),
        ('14', '2pm'), ('15', '3pm'), ('16', '4pm'), ('17', '5pm'),
        ('18', '6pm'), ('19', '7pm'), ('20', '8pm'), ('21', '9pm'), ('22', '10pm')
    ], string='Start Hour')

    start_minute = fields.Selection([
        ('0', '00'), ('15', '15'), ('30', '30'), ('45', '45')
    ], string='Start Minute', default='0', readonly=True)

    end_hour = fields.Selection([
        ('10', '10am'), ('11', '11am'), ('12', '12pm'), ('13', '1pm'),
        ('14', '2pm'), ('15', '3pm'), ('16', '4pm'), ('17', '5pm'),
        ('18', '6pm'), ('19', '7pm'), ('20', '8pm'), ('21', '9pm'), ('22', '10pm')
    ], string='End Hour')

    end_minute = fields.Selection([
        ('0', '00'), ('15', '15'), ('30', '30'), ('45', '45')
    ], string='End Minute', default='0', readonly=True)

    @api.onchange('timeslot_start_date', 'timeslot_end_date', 'start_hour', 'end_hour')
    def onchange_update_timeslot_details(self):
        if not self.timeslot_start_date or not self.timeslot_end_date or not self.start_hour or not self.end_hour:
            return

        if self.timeslot_start_date > self.timeslot_end_date or self.start_hour >  self.end_hour:
            raise ValidationError('The start date must be earlier than the end date, and the start time must not be later than the end time.')

        start_hour = int(self.start_hour)
        end_hour = int(self.end_hour)

        if start_hour >= end_hour:
            return  # Prevent invalid interval

        new_lines = []

        current_date = self.timeslot_start_date
        while current_date <= self.timeslot_end_date:
            for hour in range(start_hour, end_hour):
                start_time = datetime.combine(current_date, datetime.min.time()) + timedelta(hours=hour)
                end_time = start_time + timedelta(hours=1)

                new_lines.append((0, 0, {
                    'date': current_date,
                    'start_time': start_time.hour + start_time.minute / 60,
                    'end_time': end_time.hour + end_time.minute / 60,
                }))
            current_date += timedelta(days=1)

        self.timeslot_slice_list = [(5, 0, 0)] + new_lines

    def action_create_trainer_bookings(self):
        trainer = self.trainer_id
        if not trainer:
            raise UserError("Please select a trainer.")

        # Get user's timezone from context
        user_tz = self.env.user.tz or 'UTC'
        local_tz = timezone(user_tz)

        for detail in self.timeslot_slice_list:
            # Convert float to hour
            start_hour = int(detail.start_time)
            end_hour = int(detail.end_time)

            # Build naive local datetime
            local_start = datetime.combine(detail.date, datetime.min.time()) + timedelta(hours=start_hour)
            local_end = datetime.combine(detail.date, datetime.min.time()) + timedelta(hours=end_hour)

            # Localize and convert to UTC
            utc_start = local_tz.localize(local_start).astimezone(UTC)
            utc_end = local_tz.localize(local_end).astimezone(UTC)

            self.env['trainer.booking'].create({
                'trainer_id': trainer.id,
                'booking_date': detail.date,
                'datetime_start': utc_start.replace(tzinfo=None),
                'datetime_end': utc_end.replace(tzinfo=None),
                'start_hour': str(start_hour),
                'start_minute': '0',
                'end_hour': str(end_hour),
                'end_minute': '0',
                'state': 'open',
            })

        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }

        #Display Notification
        # return {
        #     'type': 'ir.actions.client',
        #     'tag': 'display_notification',
        #     'params': {
        #         'title': 'Trainer Bookings Created',
        #         'message': 'All slots have been created as trainer bookings.',
        #         'type': 'success',
        #         'sticky': False,
        #     }
        # }



class WizEditTimeslotList(models.TransientModel):
    _name = 'wiz.edit.timeslot.details'
    _description = 'Edit/Create Timeslot Details'

    date = fields.Date('Date')
    timeslot_id = fields.Many2one('wiz.edit.timeslot', string="Timeslot ID")
    trainer_id = fields.Many2one(related="timeslot_id.trainer_id")
    start_time = fields.Float('Start Time')  # or use fields.Datetime or fields.Char
    end_time = fields.Float('End Time')

