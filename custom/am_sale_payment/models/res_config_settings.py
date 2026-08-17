# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    deposit_product_id = fields.Many2one(
        'product.product',
        string='Deposit Product',
        config_parameter='am.deposit.product',
    )
    ihp_product_id = fields.Many2one(
        'product.product',
        string='In-House Payment Product',
        config_parameter='am.ihp.product',
    )
