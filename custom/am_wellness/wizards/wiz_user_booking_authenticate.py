from odoo import api, fields, models, _
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError, AccessDenied
from datetime import datetime, timedelta
from pytz import UTC
import pytz
import logging

_logger = logging.getLogger(__name__)


class WizUserBookingAuthenticate(models.TransientModel):
    _name = 'wiz.user.booking.authenticate'
    _description = 'Booking Authenticate'

    booking_id = fields.Many2one('service.booking', 'Booking')
    datetime_start = fields.Datetime('Start Time', readonly=True)
    datetime_end = fields.Datetime('End Time', readonly=True)
    therapist_id = fields.Many2one('hr.employee', string='Therapist', readonly=True)
    employee_id = fields.Many2one('hr.employee', 'Current User')
    badge = fields.Char(string='Staff ID', required=True)
    pwd = fields.Char('Your password')
    booking_data = fields.Text('Booking Data')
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

    @api.model
    def _search_employee_by_badge(self, badge):
        employees = self.env['hr.employee'].sudo().search([('barcode', '=', badge)])

        if not employees:
            raise ValidationError('Incorrect Staff ID or password')
        if len(employees) > 1:
            raise ValidationError('Multiple employees found')

        return employees[0]

    @api.model
    def default_get(self, fields_list):
        res = super(WizUserBookingAuthenticate, self).default_get(fields_list)
        context = self.env.context

        if context.get('default_datetime_start'):
            start = fields.Datetime.from_string(context['default_datetime_start'])
            user_tz = pytz.timezone(self.env.user.tz or 'UTC')
            start_tz = pytz.utc.localize(start).astimezone(user_tz)

            res['booking_date'] = start_tz.date()
            res['start_hour'] = str(start_tz.hour)
            res['start_minute'] = str(start_tz.minute - (start_tz.minute % 15))

        if context.get('default_datetime_end'):
            end = fields.Datetime.from_string(context['default_datetime_end'])
            user_tz = pytz.timezone(self.env.user.tz or 'UTC')
            end_tz = pytz.utc.localize(end).astimezone(user_tz)

            res['end_hour'] = str(end_tz.hour)
            res['end_minute'] = str(end_tz.minute - (end_tz.minute % 15))

        return res

    @api.model
    def _convert_to_float_time(self, dt):
        return dt.hour + dt.minute / 60.0

    def action_authenticate(self):
        """
        Route to the next action after authenticating the user, based on the context
        """
        self.ensure_one()
        employee = self._search_employee_by_badge(self.badge)
        if not employee.user_id:
            raise ValidationError('Incorrect Staff ID or password')

        user = employee.user_id
        try:
            user.with_user(user)._check_credentials(self.pwd, {'interactive': True})
        except Exception:
            raise ValidationError('Incorrect Staff ID or password')

        self.employee_id = employee

        target_company = self.therapist_id.company_id or self.env.company
        if target_company.id not in user.company_ids.ids:
            raise AccessError("You are not authorised to create a booking in this branch")

        if self.env.context.get('update_state_only') and self.env.context.get('update_state') and self.env.context.get('update_msg'):
            return self._update_state()

        return self._call_edit_wizard()

    def _call_edit_wizard(self):
        """
        Prepare the vals, and call the edit wizard
        """
        vals = {
            'therapist_id': self.therapist_id.id,
            'employee_id': self.employee_id.id,
        }

        # if the authentication is for an existing booking
        if self.booking_id:
            vals.update({
                'booking_id': self.booking_id.id,
                'datetime_start': self.booking_id.datetime_start,
                'datetime_end': self.booking_id.datetime_end,
                'booking_date': self.booking_id.booking_date,
                'start_hour': self.booking_id.start_hour,
                'start_minute': self.booking_id.start_minute,
                'end_hour': self.booking_id.end_hour,
                'end_minute': self.booking_id.end_minute,
                'couple_room': self.booking_id.couple_room,
                'partner_id': self.booking_id.partner_id.id,
                'request_therapist': self.booking_id.request_therapist,
                'recommend': self.booking_id.recommend,
                'steambath': self.booking_id.steambath,
                'hydrobath': self.booking_id.hydrobath,
                'remark': self.booking_id.remark,
                'friend': self.booking_id.friend,
                'equipment_ids': [(6, 0, self.booking_id.equipment_ids.ids)],
                'category_id': self.booking_id.category_id.id,
                'follow_up_id': self.booking_id.follow_up_id.id,
            })

        # if the authentication is for a new booking
        else:
            vals.update({
                'booking_date': self.booking_date,
                'start_hour': self.start_hour,
                'start_minute': self.start_minute,
                'end_hour': self.end_hour,
                'end_minute': self.end_minute,
            })

        odoobot = self.env.ref('base.user_root')
        wiz_id = self.env['wiz.edit.booking'].with_user(odoobot).create(vals)

        return {
            'type': 'ir.actions.act_window',
            'name': 'Booking Details',
            'res_model': 'wiz.edit.booking',
            'res_id': wiz_id.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def cancel(self):
        return {'type': 'ir.actions.act_window_close', 'special': 'cancel'}

    def _update_state(self):
        """
        Update the booking state
        """
        self.ensure_one()

        if not self.booking_id:
            return {'type': 'ir.actions.act_window_close'}

        state = self.env.context.get('update_state')
        update_msg = self.env.context.get('update_msg')
        self.booking_id.write({'state': state})
        message = _("Service Booking %s by %s") % (update_msg, self.employee_id.name)
        odoobot = self.env.ref('base.user_root')
        self.booking_id.with_user(odoobot).message_post(
            body=message,
            message_type='notification',
            subtype_xmlid='mail.mt_note',
        )
        return {'type': 'ir.actions.act_window_close'}
