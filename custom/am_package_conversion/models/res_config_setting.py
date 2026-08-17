from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    package_conversion_product_id = fields.Many2one(
        'product.product',
        'Product for Conversion',
        domain="[('type', '=', 'service')]",
        config_parameter='sale.conversion.product',
        help='Product used to record the usage of package conversion amount on sale order and invoice')

    upgrade_admin_fee = fields.Many2one(
        'product.product',
        string='Upgrade Admin Fee Product',
        config_parameter='fitness.upgrade.admin.fee'
    )
