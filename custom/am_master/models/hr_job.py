from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class HrJob(models.Model):
    _inherit = 'hr.job'

    is_therapist    = fields.Boolean('Is Therapist')
    is_consultant   = fields.Boolean('Is Consultant')
    is_body_therapist = fields.Boolean('Is Body Therapist')
    is_personal_trainer = fields.Boolean('Is Personal Trainer')
    is_instructor = fields.Boolean('Is Instructor')
    code = fields.Char('Code')
    user_template_id = fields.Many2one(
        'res.users',
        string='User Template',
        domain=[('active', '=', False)],
        context={'active_test': False},
        help='Inactive user template to duplicate when creating users from employees in this job position.',
    )
