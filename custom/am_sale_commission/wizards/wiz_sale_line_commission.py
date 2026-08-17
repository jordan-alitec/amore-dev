from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizSaleLineCommission(models.TransientModel):
    _name = 'wiz.sale.line.commission'
    _description = 'Update Sale Line Commission'

    sale_line_id = fields.Many2one('sale.order.line', string='Sale Line')
    consultant_1_id = fields.Many2one('hr.employee', string='Consultant 1')
    consultant_2_id = fields.Many2one('hr.employee', string='Consultant 2')
    therapist_1_id = fields.Many2one('hr.employee', string='Therapist 1')
    therapist_2_id = fields.Many2one('hr.employee', string='Therapist 2')
    consultant = fields.Boolean()
    consultant_visible = fields.Boolean()
    therapist_visible = fields.Boolean()

    def action_update_commission(self):
        vals = {
            'consultant_1_id': self.consultant_1_id.id,
            'consultant_2_id': self.consultant_2_id.id,
            'therapist_1_id': self.therapist_1_id.id,
            'therapist_2_id': self.therapist_2_id.id,
        }
        self.sale_line_id.write(vals)
        return
