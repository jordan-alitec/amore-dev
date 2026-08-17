from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class ServicePackage(models.Model):
    _inherit = 'service.package'

    corp_sale_id = fields.Many2one('corporate.sale', string='Corporate Sale')
