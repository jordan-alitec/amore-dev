from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
import logging

_logger = logging.getLogger(__name__)


class WizCancelBookingWithExtension(models.TransientModel):
    _name = 'wiz.cancel.booking.with.extension'
    _description = 'Wizard to Cancel Booking with Package Extension'

    class_booking_id = fields.Many2one('class.booking', 'Class Booking', required=True)
    partner_id = fields.Many2one('res.partner', 'Member', required=True)
    service_package_id = fields.Many2one('service.package', 'Service Package', required=True)
    extend_package = fields.Boolean('Extend Package', default=True, help='Extend package as compensation')
    duration = fields.Integer('Extension Duration', default=1)
    duration_unit = fields.Selection([('day', 'Days'), ('month', 'Months')], default='day')
    reason = fields.Text('Cancellation Reason', required=False)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'class_booking_id' in self.env.context:
            booking = self.env['class.booking'].browse(self.env.context['class_booking_id'])
            res.update({
                'partner_id': booking.partner_id.id,
                'service_package_id': booking.service_package_id.id,
                'reason': f'Booking cancellation: {booking.class_schedule_id.class_id.name} - {booking.class_schedule_id.start_datetime}'
            })
        return res

    @api.onchange('extend_package')
    def _onchange_extend_package(self):
        if not self.extend_package:
            self.duration = 0
            self.duration_unit = 'day'

    def action_cancel_with_extension(self):
        """Cancel booking and optionally extend package"""
        self.ensure_one()
        
        if self.extend_package and (not self.duration or self.duration <= 0):
            raise ValidationError('Duration must be greater than 0 when extending package')
        
        # Cancel the booking
        self.class_booking_id.state = 'cancelled'
        
        # Handle package usage based on attendance status
        booking = self.class_booking_id
        if booking.state == 'attended' and booking.package_usage_id:
            # For attended bookings, package usage was already deducted
            # No need to reverse it, just extend if requested
            pass
        else:
            # For non-attended bookings, package usage was not deducted
            # So no need to handle package usage reversal
            pass
        
        # Extend package if requested
        if self.extend_package:
            # Note: duration and duration_unit are passed but ignored by create_booking_cancellation_extension,
            # which always applies exactly 1 day regardless of what is set here.
            extension = self.env['package.extension'].create_booking_cancellation_extension(
                class_booking_id=self.class_booking_id.id,
                duration=self.duration,
                duration_unit=self.duration_unit,
                reason=self.reason
            )
        
        # Move next waiting list member (same queue scope as the cancelled booking)
        self.class_booking_id.class_schedule_id.next_waiting_list(
            from_mobile_app=self.class_booking_id.from_mobile_app
        )
        
        # Show success message
        message = "Booking cancelled."
        if self.extend_package:
            message += f" Package extended by {self.duration} {self.duration_unit}(s)."
        
        return
