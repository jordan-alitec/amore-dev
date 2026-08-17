# -*- coding: utf-8 -*-

from odoo import api, fields, models


class AccountMove(models.Model):
    _inherit = 'account.move'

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
            move_type = vals.get('move_type') or 'entry'
            if move_type not in ('out_invoice', 'out_refund'):
                continue
            if self.env.context.get('skip_am_pos_terminal_check'):
                continue
            tid = Terminal._am_require_context_terminal_id()
            if tid:
                vals['terminal_id'] = tid
        return super().create(vals_list)
