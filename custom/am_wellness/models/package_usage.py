from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class PackageUsage(models.Model):
    _inherit = 'package.usage'

    therapy_order_id = fields.Many2one('therapy.order', 'Therapy Order', ondelete='restrict')
    deductor_id = fields.Many2one('hr.employee', 'Deductor', ondelete='restrict')
    has_signed_form = fields.Boolean('Signed Form', compute='_compute_has_signed_form', store=False)

    def action_therapy_update(self):
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Therapy Order',
            'view_mode': 'form',
            'res_model': 'therapy.order',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': self.therapy_order_id.id
        }
        return action

    @api.depends('therapy_order_id.signed_form')
    def _compute_has_signed_form(self):
        for rec in self:
            rec.has_signed_form = rec.therapy_order_id and rec.therapy_order_id.signed_form and True or False
