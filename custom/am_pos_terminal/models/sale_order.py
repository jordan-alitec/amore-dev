# -*- coding: utf-8 -*-

from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    terminal_id = fields.Many2one(
        'am.pos.terminal',
        string='POS Terminal',
        readonly=True,
        copy=False,
    )

    @api.model_create_multi
    def create(self, vals_list):
        Terminal = self.env['am.pos.terminal']
        for vals in vals_list:
            if vals.get('terminal_id'):
                continue
            tid = Terminal._am_require_context_terminal_id()
            if tid:
                vals['terminal_id'] = tid
        return super().create(vals_list)

    def _prepare_invoice(self):
        vals = super()._prepare_invoice()
        if self.terminal_id:
            vals['terminal_id'] = self.terminal_id.id
        return vals
