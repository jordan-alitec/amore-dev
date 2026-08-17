from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    loyalty_product_id = fields.Many2one(
        'product.product',
        'Product for Loyalty Usage',
        domain="[('type', '=', 'service')]",
        config_parameter='sale.loyalty_use_id',
        help='Product used to record the usage of loyalty points')

    conversion_rate = fields.Integer('Number of points for $1', config_parameter='sale.loyalty_conversion_rate')
    earn_rate = fields.Float('$ for 1 Point', config_parameter='sale.loyalty_earn_rate')
    max_product_redeem_point = fields.Integer('Product Max Redeem per order', config_parameter='sale.loyalty_product_max_redeem_point')