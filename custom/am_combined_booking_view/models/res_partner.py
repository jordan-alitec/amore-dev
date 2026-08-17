from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def show_service_booking(self):
        self.ensure_one()
        domain = [
            ('partner_id', '=', self.id),
        ]
        action = {
            'type': 'ir.actions.act_window',
            'name': f'{self.membership} - All Bookings',
            'view_mode': 'tree',
            'res_model': 'combined.booking.view',
            'views': [
                (False, 'tree')
            ],
            'target': 'current',
            'domain': domain,
            'context': {'default_partner_id': self.id},
        }
        return action