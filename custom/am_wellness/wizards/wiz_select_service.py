from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizSelectService(models.TransientModel):
    _name = 'wiz.select.service'
    _description = 'Wizard to select service'

    therapy_id = fields.Many2one('therapy.order', string='Therapy')
    line_ids = fields.One2many('wiz.select.service.line', 'wiz_id', string='Services')
    keyword_search = fields.Char(string='Search')

    selected_service_ids = fields.Many2many('product.activity', string='Selected Services (Temp)')

    def button_filter(self):
        already_selected = set(self.selected_service_ids.ids) | set(
            self.line_ids.filtered(lambda l: l.selected).mapped('service_id').ids
        )
        already_selected = list(already_selected)
        action = self.therapy_id.button_add_service(keyword=self.keyword_search)
        if not action:
            return
        wiz = self.env['wiz.select.service'].browse(action.get('res_id'))
        if not wiz:
            return action

        wiz.write({
            'keyword_search': self.keyword_search,
            'selected_service_ids': [(6, 0, already_selected)],
        })
        wiz.line_ids.filtered(lambda l: l.service_id.id in already_selected).write({'selected': True})
        lines = wiz.line_ids.sorted(key=lambda l: (l.service_id.display_name or ''))
        selected_lines = [l for l in lines if l.service_id.id in already_selected]
        other_lines = [l for l in lines if l.service_id.id not in already_selected]
        sorted_lines = selected_lines + other_lines

        new_lines_commands = []
        for l in sorted_lines:
            new_lines_commands.append((0, 0, {
                'service_id': l.service_id.id,
                'selected': l.selected,
            }))
        wiz.write({
            'line_ids': [(5, 0, 0)] + new_lines_commands,
        })
        return action

    def button_add_service(self):
        """Add all selected services, including those from previous searches"""
        therapist_id = self.therapy_id.default_therapist_id
        selected_lines = self.line_ids.filtered(lambda r: r.selected)

        # Build a note map for lines selected in current search
        note_map = {line.service_id.id: line.note for line in selected_lines}

        all_selected_ids = self.selected_service_ids.ids + selected_lines.mapped('service_id').ids
        all_selected_ids = list(set(all_selected_ids))

        vals = [(0, 0, {
            'product_activity_id': sid,
            'therapist_id': therapist_id and therapist_id.id or False,
            'note': note_map.get(sid, False),
        }) for sid in all_selected_ids]
        self.therapy_id.write({'line_ids': vals})


class WizSelectServiceLine(models.TransientModel):
    _name = 'wiz.select.service.line'
    _description = 'Wizard to select service line'

    wiz_id = fields.Many2one('wiz.select.service', string='Wizard', ondelete='cascade')
    service_id = fields.Many2one('product.activity', string='Service')
    selected = fields.Boolean('Selected', default=False)
    note = fields.Text('Note')

