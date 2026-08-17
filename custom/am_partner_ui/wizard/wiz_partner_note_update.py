# -*- coding: utf-8 -*-

from odoo import fields, models


class WizPartnerNoteUpdate(models.TransientModel):
    _name = 'wiz.partner.note.update'
    _description = 'Update Partner Note Wizard'

    partner_id = fields.Many2one('res.partner', string='Partner')
    comment = fields.Html('Note')

    def action_confirm(self):
        self.ensure_one()
        self.partner_id.comment = self.comment
        return {'type': 'ir.actions.act_window_close'}
