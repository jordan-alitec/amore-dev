# -*- coding: utf-8 -*-
from odoo import fields, models, api


class AccountMove(models.Model):
    _inherit = 'account.move'

    has_wellness = fields.Boolean(
        string='Has Wellness',
        compute='_compute_division_flags',
    )
    has_fitness = fields.Boolean(
        string='Has Fitness',
        compute='_compute_division_flags',
    )
    has_pt = fields.Boolean(
        string='Has Personal Trainer',
        compute='_compute_division_flags',
    )

    @api.depends('invoice_line_ids.product_id.division')
    def _compute_division_flags(self):
        for move in self:
            divisions = set(move.invoice_line_ids.mapped('product_id.division'))
            move.has_wellness = 'wellness' in divisions
            move.has_fitness = 'fitness' in divisions
            move.has_pt = 'pt' in divisions
