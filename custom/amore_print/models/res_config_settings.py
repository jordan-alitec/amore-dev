# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    receipt_terms = fields.Text(
        string='Receipt T&C',
        help='Terms and conditions printed at the bottom of every sale receipt PDF.',
    )

    def get_values(self):
        res = super().get_values()
        res['receipt_terms'] = self.env['ir.config_parameter'].sudo().get_param('amore_print.receipt_terms', '')
        return res

    def set_values(self):
        super().set_values()
        self.env['ir.config_parameter'].sudo().set_param('amore_print.receipt_terms', self.receipt_terms or '')
