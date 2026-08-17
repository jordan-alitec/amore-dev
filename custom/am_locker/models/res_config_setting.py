from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    locker_rental_product_id = fields.Many2one(
        'product.product',
        domain="[('type', '=', 'service')]",
        string='Locker Rental Product',
        config_parameter='locker.rental.product'
    )