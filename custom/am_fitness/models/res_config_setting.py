from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    suspension_product_id = fields.Many2one(
        'product.product',
        domain="[('type', '=', 'service')]",
        string='Miscellaneous Service Product',
        config_parameter='suspension.product'
    )



    upgrade_fee = fields.Many2one(
        'product.product',
        string='Upgrade Fee',
        config_parameter='fitness.upgrade.fee'
    )

