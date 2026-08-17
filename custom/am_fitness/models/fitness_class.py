from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class FitnessClass(models.Model):
    _name = 'fitness.class'
    _description = 'Fitness Class'
    _order = 'name asc'

    name = fields.Char('Name', required=True)
    code = fields.Char('Code', required=True)
    company_id = fields.Many2one('res.company', 'Branch')
 
    _sql_constraints = [
        ('unique_fitness_class_code', 'unique(code)', 'The class code must be unique.')
    ]
    