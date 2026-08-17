from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WellnessEquipment(models.Model):
    _name = 'wellness.equipment'
    _description = 'Wellness Equipment'

    name = fields.Char(string='Name', required=True)