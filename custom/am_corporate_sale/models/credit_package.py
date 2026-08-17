from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class CreditPackage(models.Model):
    _inherit = 'credit.package'

    corp_sale_id = fields.Many2one('corporate.sale', string='Corporate Sale')


