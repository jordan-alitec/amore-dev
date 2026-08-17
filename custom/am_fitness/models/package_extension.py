# -*- coding: utf-8 -*-

from odoo import api, fields, models
from odoo.exceptions import UserError
from datetime import timedelta
import pytz
import logging

_logger = logging.getLogger(__name__)


class PackageExtension(models.Model):
    _inherit = 'package.extension'

    action_ids = fields.One2many('package.extension.action', 'package_extension_id', string='Package Extension Actions')
    overlapping_package_ids = fields.Many2many(
        'service.package',
        'package_extension_overlapping_rel',
        'extension_id', 'package_id',
        string='Overlapping Packages', readonly=True,
    )

    def _get_new_extended_date(self):
        """Return the target new expiry date for this extension record."""
        self.ensure_one()
        done_action = self.action_ids.filtered(lambda r: r.state == 'done')
        if done_action:
            return done_action[0].date2
        # Not yet approved — compute from missed period + current package extended date
        if not self.service_package_id or not self.missed_period_date_start or not self.missed_period_date_end:
            return False
        days = (self.missed_period_date_end - self.missed_period_date_start).days + 1
        return self.service_package_id.extended_date + timedelta(days=days)

    def button_refresh_overlapping(self):
        self.ensure_one()
        if not self.service_package_id:
            return
        new_date = self._get_new_extended_date()
        if not new_date:
            return
        overlapping = self.env['service.package'].search([
            ('partner_id', '=', self.partner_id.id),
            ('division', '=', 'fitness'),
            ('id', '!=', self.service_package_id.id),
            ('start_date', '<=', new_date),
            ('state', 'not in', ['cancelled']),
        ])
        self.overlapping_package_ids = overlapping

    def button_testing(self):
        self.ensure_one()
        self._execute_extension(test_mode=True)

    def button_approve(self):
        self.ensure_one()
        self._execute_extension(test_mode=False)
        return super().button_approve()

    def button_cancel(self):
        self.ensure_one()
        was_approved = self.state == 'approved'
        res = super().button_cancel()
        if self.division != 'fitness' or not was_approved:
            return res
        for action in self.action_ids.filtered(lambda r: r.state == 'done'):
            note = 'Extension reversed because the package extension request was cancelled.'
            action.service_package_id.extend_package(action.date1, note=note)
            action.state = 'cancelled'
        return res

    @api.model
    def create_booking_cancellation_extension(self, class_booking_id, duration, duration_unit, reason):
        """Add 1 day directly to the booking's package when a class is cancelled with extension."""
        booking = self.env['class.booking'].browse(class_booking_id)
        if not booking or not booking.service_package_id:
            return False
        try:
            schedule = booking.class_schedule_id
            branch = schedule.company_id.name if schedule and schedule.company_id else ''
            class_name = schedule.class_id.name if schedule and schedule.class_id else ''
            date_time = ''
            if schedule and schedule.start_datetime:
                user_tz = pytz.timezone(self.env.user.tz or 'Asia/Singapore')
                start_utc = pytz.UTC.localize(schedule.start_datetime) if schedule.start_datetime.tzinfo is None else schedule.start_datetime
                start_local = start_utc.astimezone(user_tz)
                date_time = start_local.strftime('%d/%m/%Y %I:%M %p')
            details = []
            if date_time:
                details.append(f'Date/Time: {date_time}')
            if branch:
                details.append(f'Branch: {branch}')
            if class_name:
                details.append(f'Class: {class_name}')
            if reason:
                details.append(f'Reason: {reason}')
            note_suffix = '. '.join(details)
            note = f'1 day extension due to class cancellation. Booking {booking.id}'
            if note_suffix:
                note += f'. {note_suffix}'
            pkg = booking.service_package_id
            pkg.extend_package(pkg.extended_date + timedelta(days=1), note=note)
        except Exception as e:
            _logger.warning(f'Failed to extend package for booking {booking.id}: {e}')
        return True

    def _execute_extension(self, test_mode=True):
        self.ensure_one()

        today = fields.Date.today()
        from_date = self.missed_period_date_start
        to_date = self.missed_period_date_end

        if not from_date or not to_date or not (today > to_date >= from_date):
            raise UserError("Please ensure the missed period is entirely in the past.")

        usage_count = self.env['package.usage'].search_count([
            ('partner_id', '=', self.partner_id.id),
            ('service_package_id.division', '=', 'fitness'),
            ('state', '=', 'used'),
            ('usage_date', '>=', from_date),
            ('usage_date', '<=', to_date),
        ])
        if usage_count > 0:
            raise UserError("There are some usage during that period.")

        package_at_start = self.partner_id.get_gym_package_at_date(booking_date=from_date)
        if not package_at_start:
            raise UserError(f'No active package found at the start of the period ({from_date}).')

        days = (to_date - from_date).days + 1
        old_date = package_at_start.extended_date
        new_date = old_date + timedelta(days=days)

        self.service_package_id = package_at_start

        prefix = '[TEST] ' if test_mode else ''
        message = f"{prefix}Package {package_at_start.id} will be extended from {old_date} to {new_date} ({days} day(s))."
        self.message_post(body=message)

        overlapping = self.env['service.package'].search([
            ('partner_id', '=', self.partner_id.id),
            ('division', '=', 'fitness'),
            ('id', '!=', package_at_start.id),
            ('start_date', '<=', new_date),
            ('state', 'not in', ['cancelled']),
        ])

        if overlapping:
            links = ', '.join(
                f'<a href="/web#id={p.id}&model=service.package&view_type=form">{p.display_name}</a>'
                for p in overlapping
            )
            self.message_post(
                body=f'⚠️ Overlapping active package(s) detected: {links}. Please review and adjust manually.'
            )
            self.overlapping_package_ids = overlapping
        else:
            self.overlapping_package_ids = [(5, 0, 0)]

        if not test_mode:
            details = [
                f'Suspension period: {from_date} to {to_date}.',
                f'Package extended by {days} day(s).',
            ]
            if self.reason:
                details.append(f'Reason: {self.reason}')
            note = ' '.join(details)
            self.env['package.extension.action'].create({
                'package_extension_id': self.id,
                'action_log': note,
                'service_package_id': package_at_start.id,
                'date1': old_date,
                'date2': new_date,
            })
            package_at_start.extend_package(new_date, note=note)


class PackageExtensionAction(models.Model):
    _name = 'package.extension.action'
    _description = 'Package Extension Action Log'

    package_extension_id = fields.Many2one('package.extension', string='Package Extension', required=True, ondelete='cascade')
    action_log = fields.Text(string='Action Log')
    service_package_id = fields.Many2one('service.package', string='Service Package')
    date1 = fields.Date(string='Date 1')
    date2 = fields.Date(string='Date 2')
    state = fields.Selection([
        ('done', 'Done'),
        ('cancelled', 'Cancelled'),
    ], string='State', default='done')
