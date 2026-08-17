from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    discount_product_id = fields.Many2one(
        'product.product',
        'Product for Discount',
        domain="[('type', '=', 'service')]",
        config_parameter='sale.discount_product_id',
        help='Product used to record the discount (item/category/order')
