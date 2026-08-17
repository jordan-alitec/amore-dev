from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizSalePos(models.TransientModel):
    _name = 'wiz.sale.pos'

    name = fields.Char('Name', required=True)
    country_code = fields.Char('Country Code')