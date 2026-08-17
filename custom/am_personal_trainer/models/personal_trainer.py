from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    is_personal_trainer = fields.Boolean('Is Trainer?', default=False,groups="hr.group_hr_user")
    trainer_type = fields.Selection([
        ('employee', 'Full Time'),
        ('freelance', 'Freelancer'),
        ], string='Trainer Type', default='employee', required=True,
        help="This field is to keep track which type is the trainer is, A full time employee will be going to timesoft application",groups="hr.group_hr_user")


    @api.constrains('trainer_type')
    def _constrain_update_employee_type(self):
        for record in self:
            record.employee_type = record.trainer_type


class HrEmployeePublic(models.Model):
    _inherit = 'hr.employee.public'

    is_personal_trainer = fields.Boolean('Is Trainer?', default=False, readonly=True)
    trainer_type = fields.Selection([
        ('employee', 'Full Time'),
        ('freelance', 'Freelancer'),
        ], string='Trainer Type', default='employee', readonly=True,
        help="This field is to keep track which type is the trainer is, A full time employee will be going to timesoft application")