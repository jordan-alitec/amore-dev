import logging

from odoo import models

_logger = logging.getLogger(__name__)


class ClassSchedule(models.Model):
    _inherit = 'class.schedule'

    def _notify_class_booking(self, template_code, booking, extra_context=None):
        self.ensure_one()
        if not booking or not booking.partner_id or not booking.partner_id.membership:
            return
        try:
            self.env['am.mobile.notification.queue'].sudo().enqueue_class_template(
                template_code=template_code,
                booking=booking,
                extra_context=extra_context or {},
            )
        except Exception:
            _logger.exception(
                "Failed to enqueue class notification %s for booking %s",
                template_code,
                booking.id if booking else False,
            )

    def _notify_bookings(self, template_code, bookings, extra_context=None):
        for booking in bookings:
            self._notify_class_booking(template_code, booking, extra_context=extra_context)

    def next_waiting_list(self, from_mobile_app=False):
        for schedule in self:
            before = schedule._first_waiting_booking(from_mobile_app=from_mobile_app)
            super(ClassSchedule, schedule).next_waiting_list(from_mobile_app=from_mobile_app)
            if before and before.exists() and before.state == 'booked':
                schedule._notify_class_booking('class_waitlist_auto_confirmed', before)
            elif before and before.exists() and before.state == 'waiting_list' and schedule.available > 0:
                schedule._notify_class_booking('class_slot_available', before)

    def button_trainer_cancel(self):
        notify_map = {}
        for schedule in self:
            notify_map[schedule.id] = schedule.booking_ids.filtered(
                lambda r: r.state in ['booked', 'waiting_list', 'show_up']
            )
        res = super().button_trainer_cancel()
        for schedule in self:
            booking_ids = notify_map.get(schedule.id) or self.env['class.booking']
            schedule._notify_bookings('class_instance_cancelled', booking_ids)
        return res

    def _cancel_class(self, reason, extension=False):
        booking_map = {}
        for schedule in self:
            booking_map[schedule.id] = schedule.booking_ids.filtered(
                lambda r: r.state in ['booked', 'waiting_list', 'show_up', 'attended']
            )
            res = super(ClassSchedule, schedule)._cancel_class(reason, extension=extension)
            booking_ids = booking_map.get(schedule.id) or self.env['class.booking']
            schedule._notify_bookings('class_instance_cancelled', booking_ids)
        return res
