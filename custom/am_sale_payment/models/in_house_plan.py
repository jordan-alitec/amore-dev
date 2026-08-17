from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class InHousePlan(models.Model):
    _name = 'in.house.plan'
    _description = 'In House Plan'

    active = fields.Boolean('Active', default=True)
    name = fields.Char('Name')
    line_ids = fields.One2many('in.house.plan.line', 'plan_id', 'Lines')


class InHousePlanLine(models.Model):
    _name = 'in.house.plan.line'
    _description = 'In House Plan Line'
    _order = 'sequence,id'

    plan_id = fields.Many2one('in.house.plan', 'Plan', ondelete='cascade')
    sequence = fields.Integer('Sequence', default=10)
    percentage = fields.Float('Percentage (%)')