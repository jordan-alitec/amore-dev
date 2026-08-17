from odoo import api, fields, models, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class WizRollbackCheckin(models.TransientModel):
    _name = 'wiz.rollback.checkin'
    _description = 'Wizard: Roll Back Check-In'

    service_booking_id = fields.Many2one('service.booking', string='Service Booking', required=True)
    therapy_order_name = fields.Char(string='Therapy Order', readonly=True)
    checkin_form_count = fields.Integer(string='Check-In Form(s)', readonly=True)

    def action_confirm(self):
        self.ensure_one()
        booking = self.service_booking_id

        # Delete wellness.in.form records
        checkin_forms = self.env['wellness.in.form'].sudo().search([('service_booking_id', '=', booking.id)])
        checkin_forms.sudo().unlink()

        # Delete therapy order and unlink from booking
        therapy_order = booking.therapy_order_id
        if therapy_order:
            booking.therapy_order_id = False
            therapy_order.sudo().unlink()

        # Roll back state
        booking.state = 'confirmed'

        # Post chatter log
        user_name = self.env.user.name
        booking.message_post(
            body=_("Check-in rolled back by %s") % user_name,
            message_type='notification',
            subtype_xmlid='mail.mt_note',
        )

        return {'type': 'ir.actions.act_window_close'}
