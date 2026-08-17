from odoo import api, fields, models, _
import datetime
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging
from pytz import UTC
import pytz

_logger = logging.getLogger(__name__)

COLOR = {
    'confirmed': '#95abf0',
    'waiting_list': '#e6db17',
    'absent': '#f98f90',
    'checked_in': '#dea520',
    'checked_out': '#e07ecd',
    'cancelled': '#deb887',
    'pending': '#bddab3',
    'off': '#bdbdbd'
}

EDIT_STATES = {'pending': [('readonly', False)], 'waiting_list': [('readonly', False)]}

TZ = 8

class ServiceBooking(models.Model):
    _name = 'service.booking'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Service Booking'
    _order = 'datetime_start desc'

    name = fields.Char('Name', default="/")
    partner_id = fields.Many2one('res.partner', 'Member', tracking=True, readonly=True,
                                 states=EDIT_STATES)
    membership = fields.Char('Membership', related='partner_id.membership', readonly=True)
    mobile = fields.Char('Mobile', related='partner_id.mobile', readonly=True)
    sms_only = fields.Boolean('SMS Only', related='partner_id.sms_only', readonly=True)

    datetime_start = fields.Datetime('Start', readonly=True, tracking=True,
                                     states=EDIT_STATES, help='Used in calendar')
    datetime_end = fields.Datetime('End', tracking=True, readonly=True,
                                   states=EDIT_STATES, help='Used in calendar')
    booking_date = fields.Date('Booking Date', readonly=True, states=EDIT_STATES)
    # booking_time_start = fields.Float('Booking Time Start', readonly=True, states=EDIT_STATES)
    # booking_time_end = fields.Float('Booking Time End', readonly=True, states=EDIT_STATES)
    # am_pm_start = fields.Selection([('am', 'AM'), ('pm', 'PM')], 'AM/PM', default='am', readonly=True, states=EDIT_STATES)
    # am_pm_end = fields.Selection([('am', 'AM'), ('pm', 'PM')], 'AM/PM', default='am', readonly=True, states=EDIT_STATES)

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

    start_time_display = fields.Char(string='Start Time', compute='_compute_formatted_times', store=True)
    end_time_display = fields.Char(string='End Time', compute='_compute_formatted_times', store=True)

    state = fields.Selection([
        ('pending', 'Pending'),
        ('confirmed', 'Confirmed'),
        ('waiting_list', 'Waiting List'),
        ('absent', 'Absent'),
        ('checked_in', 'Checked In'),
        ('checked_out', 'Checked Out'),
        ('cancelled', 'Cancelled')],
        string='Status', default='pending', readonly=True, copy=False)

    @api.depends('state')
    def _compute_color(self):
        for record in self:
            record.color = COLOR.get(record.state, '#bdbdbd')

    color = fields.Char(string='Color', compute='_compute_color')
    # sale_count = fields.Integer('Sale Order Count', compute='_compute_sale_order_count')

    consultant_id = fields.Many2one('hr.employee', 'Consultant', tracking=True)
    follow_up_id = fields.Many2one('hr.employee', 'Follow Up', tracking=True)
    company_id = fields.Many2one('res.company', 'Branch', default=lambda self: self.env.company)
    category_id = fields.Many2one('product.activity.type', 'Category')

    def action_edit(self):
        self.ensure_one()
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Service Booking',
            'view_mode': 'form',
            'res_model': 'service.booking',
            'views': [(False, 'form')],
            'target': 'current',
            'res_id': self.id
        }
        return action

    def button_waiting_list(self):
        self.ensure_one()
        self.state = 'waiting_list'

    def button_check_out(self):
        self.ensure_one()
        self.state = 'checked_out'
        self.color = COLOR.get('checked_out', 0)

    def button_new(self):
        self.ensure_one()

    def button_confirm(self):
        self.ensure_one()
        return

    def button_absent(self):
        self.ensure_one()
        return

    def button_checked_in(self):
        self.ensure_one()
        return

    def button_rollback_checkin(self):
        self.ensure_one()
        return

    def button_cancel(self):
        self.ensure_one()
        return

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _("New")) == _("New"):
                seq_date = fields.Datetime.context_timestamp(
                    self, fields.Datetime.now())
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'service.booking', sequence_date=seq_date) or _("New")

        return super().create(vals_list)

    def check_valid(self):
        return True

    @api.model
    def get_partner_bookings(self, current_booking_id):
        current_booking = self.browse(current_booking_id)

        domain = [
            ('partner_id', '=', current_booking.partner_id.id),
            ('booking_date', '=', current_booking.datetime_start)
        ]

        bookings = self.search(domain)
        return bookings.ids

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


class ClassSchedule(models.Model):
    _name = 'class.schedule'
    _description = 'Class Schedule'