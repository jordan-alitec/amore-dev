from odoo import api, fields, models, _
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError, AccessDenied
from datetime import datetime, timedelta
from pytz import UTC
import pytz
import calendar
import re
import logging

_logger = logging.getLogger(__name__)

BOOK_SERV_CODE = {
    'couple_room': 'CR',
    'request_therapist': 'RT',
    'recommend': 'REC',
    'steambath': 'SB',
    'hydrobath': 'HB',
    'remark': 'R',
    'mobile_app_booking': 'M'
}

EDIT_STATES = {'pending': [('readonly', False)], 'waiting_list': [('readonly', False)]}

class ServiceBooking(models.Model):
    _inherit = 'service.booking'

    therapy_order_id = fields.Many2one('therapy.order', 'Therapy Order', tracking=True, copy=False)
    pending_deduction = fields.Boolean('Pending Deduction', compute='_compute_pending_deduction', store=True)

    @api.depends('therapy_order_id', 'therapy_order_id.state', 'therapy_order_id.ready_for_deduction')
    def _compute_pending_deduction(self):
        for rec in self:
            rec.pending_deduction = (
                bool(rec.therapy_order_id) and
                rec.therapy_order_id.state == 'draft' and
                rec.therapy_order_id.ready_for_deduction
            )

    def action_open_therapy_order(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Therapy Order',
            'res_model': 'therapy.order',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'res_id': self.therapy_order_id.id,
            'target': 'current',
        }

    therapist_id = fields.Many2one('hr.employee', 'Therapist', tracking=True, readonly=True,
                                   states=EDIT_STATES)
    therapist_name_display = fields.Char(string='Therapist Display', compute='_compute_therapist_name_display', readonly=True)
    friend = fields.Text('Friends')

    couple_room = fields.Boolean('Couple Room', tracking=True)
    request_therapist = fields.Boolean('Request Therapist', tracking=True)
    recommend = fields.Boolean('Recommend', tracking=True)
    steambath = fields.Boolean('Steambath', tracking=True)
    hydrobath = fields.Boolean('Hydrobath', tracking=True)
    remark = fields.Text('Remark')
    mobile_app_booking = fields.Boolean('Mobile App Booking', tracking=True)
    equipment_ids = fields.Many2many('wellness.equipment', string='Equipments')

    calendar_msg = fields.Char('Calendar Message', compute='_compute_calendar_msg', store=True)
    category_code = fields.Char('Category Code', compute='_compute_category_code', store=True)
    is_password_verified = fields.Boolean('Verified', default=False)
    employee_id = fields.Many2one('hr.employee', 'Current User')
    check_in_form_count = fields.Integer('Check-in Form Count', compute='_compute_check_in_form_count')

    treatment = fields.Text('Treatment', compute='_compute_treatment')
    note = fields.Text('Notes')

    BOOKING_MONTHLY_LIMIT = 2

    def _compute_treatment(self):
        without_therapy_order_ids = self.filtered(lambda r: not r.therapy_order_id or r.therapy_order_id.state not in ['confirm'])
        for rec in without_therapy_order_ids:
            rec.treatment = ""

        with_therapy_ids = self - without_therapy_order_ids
        for rec in with_therapy_ids:
            therapy_id = rec.therapy_order_id
            deduction_ids = therapy_id.deduction_line_ids
            data = {}
            for line in deduction_ids.filtered(lambda r: r.product_activity_id and r.qty > 0):
                activity_id = line.product_activity_id
                if activity_id.id in data:
                    data[activity_id.id][1] += line.qty
                else:
                    data[activity_id.id] = [activity_id.code, line.qty]

            treatment_lst = []
            for k, y in data.items():
                item = y[1] > 1 and f'{y[0]} x {y[1]}' or f'{y[0]}'
                treatment_lst.append(item)

            treatment = '\n'.join([i for i in treatment_lst if i])
            rec.treatment = treatment

    def button_show_therapy(self):
        self.ensure_one()
        if not self.therapy_order_id:
            return

        action = {
            'type': 'ir.actions.act_window',
            'name': 'Therapy Order',
            'view_mode': 'form',
            'res_model': 'therapy.order',
            'views': [(False, 'form')],
            'target': 'current',
            'res_id': self.therapy_order_id.id
        }
        return action

    @api.depends('category_id.code')
    def _compute_category_code(self):
        for record in self:
            if record.category_id:
                record.category_code = record.category_id.code
            else:
                record.category_code = False

    @api.depends('couple_room', 'request_therapist', 'recommend', 'steambath', 'hydrobath', 'remark', 'mobile_app_booking')
    def _compute_calendar_msg(self):
        for record in self:
            msg_lst = []
            for key in BOOK_SERV_CODE:
                if record[key]:
                    msg_lst.append(BOOK_SERV_CODE[key])

            record.calendar_msg = msg_lst and "-".join(msg_lst) or ""

    @api.depends('equipment_ids')
    def _compute_equipment_names(self):
        for record in self:
            record.equipment_names = ', '.join(equipment_id.name for equipment_id in record.equipment_ids)

    equipment_names = fields.Char('Equipments Names', compute='_compute_equipment_names', readonly=True)

    @api.depends('therapist_id', 'therapist_id.short_code', 'therapist_id.barcode')
    def _compute_therapist_name_display(self):
        for record in self:
            if record.therapist_id:
                short_code = record.therapist_id.short_code or ''
                barcode = record.therapist_id.barcode or ''
                if not short_code and not barcode:
                    record.therapist_name_display = record.therapist_id.name
                else:
                    record.therapist_name_display = f"{short_code}\n{barcode}".strip()
            else:
                record.therapist_name_display = 'N/A'

    @api.depends('partner_id')
    def _compute_mobile(self):
        for record in self:
            if record.partner_id and record.partner_id.mobile:
                record.partner_mobile = record.partner_id.sms_only and record.partner_id.mobile + ' (SMS)' or record.partner_id.mobile
            else:
                record.partner_mobile = ""

    partner_mobile = fields.Char(
        'Member mobile (display)', compute='_compute_mobile', readonly=True, help="Use in Calendar"
    )

    def button_edit_note(self):
        self.ensure_one()
        vals = {
            'booking_id': self.id,
            'note': self.note,
        }
        wiz_id = self.env['wiz.booking.edit.note'].create(vals)
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Edit Note',
            'view_mode': 'form',
            'res_model': 'wiz.booking.edit.note',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id,
        }
        return action


    # CRUD method #################################################
    @api.model_create_multi
    def create(self, vals_list):
        res = super(ServiceBooking, self).create(vals_list)
        for record in res.filtered(lambda r: r.state != 'cancelled'):
            record.check_valid()
        return res

    def write(self, vals):
        res = super(ServiceBooking, self).write(vals)
        need_to_check = ('therapist_id' in vals or
                         'partner_id' in vals or 'datetime_start' in vals or 'datetime_end' in vals or
                         'mobile_app_booking' in vals or
                         ('state' in vals and vals['state'] not in ['waiting_list', 'cancelled']))
        if need_to_check:
            for record in self.filtered(lambda r: r.state != 'cancelled'):
                record.check_valid()
        return res

    def _to_user_date(self, dt_value):
        self.ensure_one()
        if not dt_value:
            return False
        return fields.Datetime.context_timestamp(self, dt_value).date()

    @api.model
    def _get_allowed_booking_window(self):
        today = fields.Date.context_today(self)
        min_date = today + timedelta(days=7)

        next_month = today.month + 1
        next_month_year = today.year
        if next_month > 12:
            next_month = 1
            next_month_year += 1

        next_month_last_day = calendar.monthrange(next_month_year, next_month)[1]
        max_date = fields.Date.from_string(
            f"{next_month_year:04d}-{next_month:02d}-{next_month_last_day:02d}"
        )
        return min_date, max_date

    @api.model
    def _validate_member_booking_rules(
        self,
        partner,
        datetime_start,
        exclude_id=False,
        mobile_app_booking=False,
        category_id=False,
        target_state=False,
    ):
        if not mobile_app_booking:
            return

        if not partner or not datetime_start:
            return

        min_date, max_date = self._get_allowed_booking_window()
        booking_date = fields.Datetime.context_timestamp(self, datetime_start).date()
        if booking_date < min_date or booking_date > max_date:
            raise UserError(
                _(
                    "Booking date must be between %(min)s and %(max)s.",
                    min=min_date.strftime('%d/%m/%Y'),
                    max=max_date.strftime('%d/%m/%Y'),
                )
            )

        counts = self._get_mobile_monthly_booking_counts(partner, datetime_start, exclude_id=exclude_id)
        if counts['normal'] >= self.BOOKING_MONTHLY_LIMIT:
            if target_state == 'waiting_list':
                if counts['waiting_list']:
                    raise UserError(_("Member already has a waiting list booking for this month."))
            else:
                raise UserError(
                    _(
                        "Member can only book %(limit)s wellness sessions per month.",
                        limit=self.BOOKING_MONTHLY_LIMIT,
                    )
                )

        if category_id and not partner.has_allowed_service_type(category_id):
            allowed_activity_ids = partner._get_allowed_service()
            allowed_type_names = sorted(
                set(allowed_activity_ids.mapped('service_type_id.name'))
            )
            allowed_text = ', '.join([n for n in allowed_type_names if n]) or _('None')
            raise UserError(
                _(
                    "No valid package found. Kindly contact the front desk for further assistance"
                )
            )

    @api.model
    def _get_mobile_monthly_booking_counts(self, partner, datetime_start, exclude_id=False):
        if not partner or not datetime_start:
            return {'normal': 0, 'waiting_list': 0}

        booking_date = fields.Datetime.context_timestamp(self, datetime_start).date()
        domain = [
            ('partner_id', '=', partner.id),
            ('mobile_app_booking', '=', True),
            ('state', '!=', 'cancelled'),
            ('id', '!=', exclude_id or 0),
        ]
        counts = {'normal': 0, 'waiting_list': 0}
        for booking in self.search(domain):
            local_date = fields.Datetime.context_timestamp(self, booking.datetime_start).date()
            if local_date.year != booking_date.year or local_date.month != booking_date.month:
                continue
            if booking.state == 'waiting_list':
                counts['waiting_list'] += 1
            else:
                counts['normal'] += 1
        return counts

    @api.model
    def _should_waitlist_mobile_monthly_overflow(self, partner, datetime_start, exclude_id=False):
        counts = self._get_mobile_monthly_booking_counts(partner, datetime_start, exclude_id=exclude_id)
        return counts['normal'] >= self.BOOKING_MONTHLY_LIMIT

    def check_valid(self):
        self.ensure_one()
        super(ServiceBooking, self).check_valid()
        self._validate_member_booking_rules(
            partner=self.partner_id,
            datetime_start=self.datetime_start,
            exclude_id=self.id,
            mobile_app_booking=self.mobile_app_booking,
            category_id=self.category_id,
            target_state=self.state,
        )

        if not self.therapist_id:
            self.state = 'waiting_list'

        else:
            # Align booking branch with therapist branch.
            if self.therapist_id.company_id and self.company_id != self.therapist_id.company_id:
                self.company_id = self.therapist_id.company_id.id

            if self.mobile_app_booking:
                self._check_therapist_calendar_availability()

            domain = [('therapist_id', '=', self.therapist_id.id), ('state', 'not in', ['waiting_list', 'cancelled'] ), '|',
                    '&', ('datetime_start', '>=', self.datetime_start), ('datetime_start', '<', self.datetime_end),
                    '&', ('datetime_end', '>', self.datetime_start), ('datetime_end', '<=', self.datetime_end)]
            overlap_count = self.env['service.booking'].search_count(domain)

            if overlap_count > 1:
                raise UserError(f'Therapist already booked for this time : Booking: {self.therapist_id.name}, {self.datetime_start} | {self.datetime_end}')

    def _check_therapist_calendar_availability(self):
        self.ensure_one()
        if not self.therapist_id or not self.datetime_start or not self.datetime_end:
            return

        domain = [
            ('employee_id', '=', self.therapist_id.id),
            ('off_day', '=', False),
            ('available_datetime_start', '<=', self.datetime_start),
            ('available_datetime_end', '>=', self.datetime_end),
        ]
        has_slot = bool(self.env['employee.calendar.available'].sudo().search(domain, limit=1))
        if not has_slot:
            raise UserError(
                _('Therapist is not available in calendar for the selected booking time.')
            )

    def _compute_check_in_form_count(self):
        for record in self:
            record.check_in_form_count = self.env['wellness.in.form'].search_count([('service_booking_id', '=', record.id)])

    def button_checked_in(self):
        self.ensure_one()

        vals = {
            'partner_id': self.partner_id.id,
            'service_booking_id': self.id,
            'nric': self.partner_id.nric_short or '',
            'nationality': self.partner_id.is_singaporean and 'Singaporean' or 'Non-Singaporean',
            'citizenship_country_id': self.partner_id.citizenship_country_id and self.partner_id.citizenship_country_id.id or False,
            # 'country_name': self.partner_id.is_singaporean and 'Singapore' or self.partner_id.country_name,
        }
        wiz_id = self.env['wiz.check.in.form'].create(vals)

        action = {
            'type': 'ir.actions.act_window',
            'name': 'Check-in Form',
            'view_mode': 'form',
            'res_model': 'wiz.check.in.form',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id,
        }
        return action

    def _check_in_and_therapy_order(self):
        self.ensure_one()
        self.state = 'checked_in'
        message = _("Service Booking checked in by %s") % (self.employee_id.name)
        odoobot = self.env.ref('base.user_root')
        self.with_user(odoobot).message_post(
            body=message,
            message_type='notification',
            subtype_xmlid='mail.mt_note',
        )

        if not self.therapy_order_id:
            self.button_create_therapy()
        return

    def button_create_therapy(self):
        self.ensure_one()
        if self.therapy_order_id:
            raise UserError('Therapy Order already created for this booking')

        if not self.partner_id:
            raise UserError('Please select a member first')

        vals = {
            'name': 'New',
            'partner_id': self.partner_id.id,
            'date': self.datetime_start,
            'default_therapist_id': self.therapist_id.id,
        }
        therapy_id = self.env['therapy.order'].create(vals)
        self.therapy_order_id = therapy_id

    @api.model
    def show_confirmation_wizard(self, vals):
        try:
            wizard_context = {
                'default_therapist_id': vals.get('therapist_id'),
                'default_booking_data': vals,
            }

            if 'start' in vals and vals['start'].get('ts'):
                start = datetime.fromtimestamp(vals['start']['ts'] / 1000, UTC)
                wizard_context['default_datetime_start'] = start

            if 'end' in vals and vals['end'].get('ts'):
                end = datetime.fromtimestamp(vals['end']['ts'] / 1000, UTC)
                wizard_context['default_datetime_end'] = end

            view = self.env.ref('am_wellness.view_wiz_user_booking_authenticate')

            action = {
                'type': 'ir.actions.act_window',
                'name': 'Booking Authenticate - To: Create',
                'res_model': 'wiz.user.booking.authenticate',
                'view_mode': 'form',
                'views': [(view.id, 'form')],
                'view_id': view.id,
                'target': 'new',
                'context': wizard_context,
            }
            return action

        except Exception as e:
            raise UserError(f"An error occurred during authentication: {str(e)}")

    def action_authenticate_edit(self):
        self.ensure_one()
        wizard_context = {
            'default_therapist_id': self.therapist_id.id,
            'default_booking_id': self.id,
        }
        view = self.env.ref('am_wellness.view_wiz_user_booking_authenticate')
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Booking Authenticate - To: Update',
            'res_model': 'wiz.user.booking.authenticate',
            'view_mode': 'form',
            'views': [(view.id, 'form')],
            'view_id': view.id,
            'target': 'new',
            'context': wizard_context,
        }
        return action

    def action_view_booking(self):
        self.ensure_one()
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Service Booking',
            'view_mode': 'form',
            'res_model': 'service.booking',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': self.id
        }
        return action

    def _prepare_authenticate_wizard(self, update_state, update_msg=None, update_state_only=True):
        self.ensure_one()
        action_map = {
            'pending': 'Reset',
            'confirmed': 'Confirm',
            'waiting_list': 'Waiting List',
            'absent': 'Absent',
            'checked_in': 'Checked In',
            'checked_out': 'Checked Out',
            'cancelled': 'Cancel',
        }
        action_text = action_map.get(update_state, update_state.capitalize())

        wizard_context = {
            'default_therapist_id': self.therapist_id.id,
            'default_booking_id': self.id,
            'update_state': update_state,
            'update_msg': update_msg,
            'update_state_only': update_state_only,
        }

        view = self.env.ref('am_wellness.view_wiz_user_booking_authenticate')
        return {
            'type': 'ir.actions.act_window',
            'name': f'Booking Authenticate - To: {action_text}',
            'res_model': 'wiz.user.booking.authenticate',
            'view_mode': 'form',
            'views': [(view.id, 'form')],
            'view_id': view.id,
            'target': 'new',
            'context': wizard_context,
        }

    def button_new(self):
        self.ensure_one()
        return self._prepare_authenticate_wizard(update_state='pending', update_msg='pending')

    def button_confirm(self):
        self.ensure_one()
        self.check_valid()
        return self._prepare_authenticate_wizard(update_state='confirmed', update_msg='confirmed')

    def button_absent(self):
        self.ensure_one()
        return self._prepare_authenticate_wizard(update_state='absent', update_msg='absent')

    # def button_checked_in(self):
    #     self.ensure_one()
    #     self.state = 'checked_in'
    #     message = _("Service Booking checked in by %s") % (self.employee_id.name)
    #     odoobot = self.env.ref('base.user_root')
    #     self.with_user(odoobot).message_post(
    #         body=message,
    #         message_type='notification',
    #         subtype_xmlid='mail.mt_note',
    #     )
    #     return True

    def button_check_out(self):
        self.ensure_one()
        record_ids = self.env['wellness.in.form'].search([('service_booking_id', '=', self.id), ('state', '=', 'checked_in')])
        record_id = len(record_ids) > 0 and record_ids[0] or False
        if record_id:
            record_id.write({'check_out_datetime': fields.Datetime.now(), 'state': 'checked_out'})
        self.state = 'checked_out'
        message = _("Service Booking checked out by %s") % (self.employee_id.name)
        odoobot = self.env.ref('base.user_root')
        self.with_user(odoobot).message_post(
            body=message,
            message_type='notification',
            subtype_xmlid='mail.mt_note',
        )
        return True


    def button_rollback_checkin(self):
        self.ensure_one()
        therapy = self.therapy_order_id
        if therapy:
            if therapy.line_ids:
                raise UserError(_('Cannot roll back: the Therapy Order already has therapy lines.'))
            if therapy.deduction_line_ids:
                raise UserError(_('Cannot roll back: the Therapy Order already has deduction lines.'))

        checkin_form_count = self.env['wellness.in.form'].search_count([('service_booking_id', '=', self.id)])

        wiz = self.env['wiz.rollback.checkin'].create({
            'service_booking_id': self.id,
            'therapy_order_name': therapy.name if therapy else '',
            'checkin_form_count': checkin_form_count,
        })

        return {
            'type': 'ir.actions.act_window',
            'name': 'Roll Back Check-In',
            'view_mode': 'form',
            'res_model': 'wiz.rollback.checkin',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz.id,
        }

    def button_cancel(self):
        self.ensure_one()
        return self._prepare_authenticate_wizard(update_state='cancelled', update_msg='cancelled')

    def button_authenticate_edit(self):
        self.ensure_one()
        wizard_context = {
            'default_therapist_id': self.therapist_id.id,
            'default_booking_id': self.id,
        }
        view = self.env.ref('am_wellness.view_wiz_user_booking_authenticate')
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Booking Authenticate - To: Update',
            'res_model': 'wiz.user.booking.authenticate',
            'view_mode': 'form',
            'views': [(view.id, 'form')],
            'view_id': view.id,
            'target': 'new',
            'context': wizard_context,
        }
        return action

    def button_update_consultant(self):
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Update Consultant',
            'view_mode': 'form',
            'res_model': 'wiz.update.consultant',
            'target': 'new',
            'context': {'default_service_booking_ids': self.ids}
        }
        return action

    def button_show_check_in_form(self):
        self.ensure_one()
        record_ids = self.env['wellness.in.form'].search([('service_booking_id', '=', self.id)])

        _logger.info(record_ids)

        action = {
            'type': 'ir.actions.act_window',
            'name': 'Check-in Form',
            'view_mode': 'form',
            'res_model': 'wellness.in.form',
            'views': [(False, 'tree'), (False, 'form')],
            'target': 'new',
            'domain': [('id', 'in', record_ids.ids)],
        }
        if len(record_ids) == 1:
            action['views'] = [(False, 'form')]
            action['res_id'] = record_ids[0].id
        return action

    def button_show_log(self):
        self.ensure_one()
        msg = self.get_log_history()
        action = {
                'type': 'ir.actions.act_window.message',
                'title': _('Log History'),
                'message': msg,
                'close_button_title': 'Close',
                'is_html_message': False,
            }
        return action

    def get_log_history(self):
        self.ensure_one()

        messages = self.env['mail.message'].sudo().search([
            ('model', '=', 'service.booking'),
            ('res_id', '=', self.id),
            ('message_type', '=', 'notification'),
            ('subtype_id', '=', self.env.ref('mail.mt_note').id)
        ], order='date desc, id desc')

        log_entries = []
        user_tz = pytz.timezone(self.env.user.tz or 'UTC')

        def clean_html(text):
            if not text:
                return ''
            clean = re.sub(r'<[^>]+>', '', text)
            clean = ' '.join(clean.split())
            return clean

        def format_tracking_value(tracking_value):
            field = tracking_value.field_desc

            if tracking_value.field_type == 'datetime':
                user_tz = pytz.timezone(self.env.user.tz or 'UTC')

                old_value = ''
                if tracking_value.old_value_datetime:
                    old_dt = pytz.utc.localize(tracking_value.old_value_datetime).astimezone(user_tz)
                    old_value = old_dt.strftime("%d/%m/%Y %I:%M %p")

                new_value = ''
                if tracking_value.new_value_datetime:
                    new_dt = pytz.utc.localize(tracking_value.new_value_datetime).astimezone(user_tz)
                    new_value = new_dt.strftime("%d/%m/%Y %I:%M %p")
            else:
                old_value = tracking_value.old_value_char or tracking_value.old_value_text or str(
                    tracking_value.old_value_integer) if tracking_value.old_value_integer is not None else ''
                new_value = tracking_value.new_value_char or tracking_value.new_value_text or str(
                    tracking_value.new_value_integer) if tracking_value.new_value_integer is not None else ''

                value_map = {'1': 'Yes', '0': 'None'}
                old_value = value_map.get(old_value, old_value)
                new_value = value_map.get(new_value, new_value)

            if not (old_value or new_value):
                return None

            if old_value or new_value:
                if old_value and new_value:
                    return f"* {tracking_value.field_desc}: {old_value} → {new_value}"
                elif new_value:
                    return f"* {tracking_value.field_desc}: {new_value}"
                elif old_value:
                    return f"* {tracking_value.field_desc}: {old_value}"
            return None

        entries = []
        for msg in messages:
            local_dt = pytz.utc.localize(msg.date).astimezone(user_tz)
            formatted_date = local_dt.strftime("%d %b %Y %H:%M:%S")
            message_text = clean_html(msg.body)

            entry_lines = [f"{formatted_date}: {message_text}" if message_text else f"{formatted_date}:"]

            if msg.tracking_value_ids:
                for tracking in msg.tracking_value_ids:
                    tracking_text = format_tracking_value(tracking)
                    if tracking_text:
                        entry_lines.append(tracking_text)

            entries.append('\n'.join(entry_lines))

        return '\n'.join(entries)
