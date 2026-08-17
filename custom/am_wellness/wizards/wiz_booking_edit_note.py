from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizBookingEditNote(models.TransientModel):
    _name = 'wiz.booking.edit.note'
    _description = 'Edit Note of a service booking'

    booking_id = fields.Many2one('service.booking', string='Booking')
    note = fields.Text(string='Note')

    def button_confirm(self):
        booking_id = self.booking_id
        booking_id.sudo().write({'note': self.note})
        return