from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class PackageUsage(models.Model):
    _inherit = 'package.usage'

    trainer_id = fields.Many2one('hr.employee', string='PT Name')
    pt_booking_id = fields.Many2one(
        "trainer.booking",
        string="PT Booking",
        help="Set when this package usage was created due to a PT booking/check-in.",
        index=True,
        ondelete="set null",
    )