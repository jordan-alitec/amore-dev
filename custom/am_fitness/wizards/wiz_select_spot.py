from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizSelectSpot(models.TransientModel):
    _name = 'wiz.select.spot'
    _description = 'Select Spot for class booking'

    class_booking_id = fields.Many2one('class.booking', 'Class Booking')

    spot = fields.Selection(
        selection=lambda self: self._get_available_spot_selection(),
        string='Selected Spot',
    )

    @api.model
    def _get_available_spot_selection(self):
        # Default to all 30 spots if no record
        available_spot_str = self._context.get('default_available_spot')
        if not available_spot_str:
            return [(str(i), str(i)) for i in range(1, 31)]

        spot_list = [s.strip() for s in available_spot_str.split(',') if s.strip().isdigit()]
        return [(s, s) for s in spot_list]

    def action_select_spot(self):
        self.ensure_one()
        if not self.spot:
            return

        # Update the class booking with the selected spot
        self.class_booking_id._set_spot(int(self.spot))
        return