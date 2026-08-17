from odoo import models


class WizEditClassSchedule(models.TransientModel):
    _inherit = 'wiz.edit.class.schedule'

    def confirm_modify(self):
        self.ensure_one()
        schedule = self.class_schedule_id
        old_class_name = schedule.class_id.name if schedule.class_id else ''
        old_replacement_id = schedule.replacement_instructor_id.id if schedule.replacement_instructor_id else False
        old_replacement_name = schedule.replacement_instructor_id.name if schedule.replacement_instructor_id else ''

        res = super().confirm_modify()

        booking_ids = schedule.booking_ids.filtered(
            lambda r: r.state in ['booked', 'waiting_list', 'show_up']
        )
        queue = self.env['am.mobile.notification.queue'].sudo()

        # Class type changed
        if self.class_id and old_class_name and self.class_id.name != old_class_name:
            for booking in booking_ids:
                queue.enqueue_class_template(
                    template_code='class_type_changed',
                    booking=booking,
                    extra_context={
                        'old_class_name': old_class_name,
                        'new_class_name': self.class_id.name,
                    },
                )

        # Instructor replaced
        new_replacement_id = schedule.replacement_instructor_id.id if schedule.replacement_instructor_id else False
        if new_replacement_id and new_replacement_id != old_replacement_id:
            for booking in booking_ids:
                queue.enqueue_class_template(
                    template_code='class_instructor_replaced',
                    booking=booking,
                    extra_context={
                        'replacement_instructor_name': schedule.replacement_instructor_id.name or old_replacement_name,
                    },
                )

        return res
