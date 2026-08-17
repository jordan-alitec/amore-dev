from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    admin_fee_product_id = fields.Many2one(
        'product.product',
        string='Admin Fee Product',
        config_parameter='misc.admin.fee',
    )
