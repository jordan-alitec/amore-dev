from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)

# obseleted
class WizRegisterInstructorAttendance(models.TransientModel):
    _name = 'wiz.register.instructor.attendance'
    _description = 'Registration of Instructor Attendance'


    badge = fields.Char('Staff ID')
    password = fields.Char('Password')

    def _get_user(self):
        employee_id = self.env['hr.employee'].sudo().search([('barcode', '=', self.badge)])
        if not employee_id:
            raise UserError('Invalid Staff ID (employee record not found')

        if len(employee_id) > 1:
            raise UserError('Invalid Staff ID (multiple employee records found)')

        user_id = employee_id.user_id
        if not user_id:
            raise UserError('Invalid Staff ID (user not found)')

        if self.env.company.id not in user_id.company_ids.ids:
            raise UserError('Your user account does not have access to this branch.')

        if not user_id.has_group('am_fitness.group_fitness_instructor'):
            raise UserError('Invalid Staff ID (not fitness instructor)')

        return user_id


    def action_register(self):
        if not self.badge:
            raise UserError('Please enter your Staff ID')

        user_id = self._get_user()
        try:
            user_id.with_user(user_id)._check_credentials(self.password, {'interactive': True})
        except Exception:
            raise ValidationError('Incorrect Staff ID or password')

        vals = {'employee_id': user_id.id, 'check_in': fields.Datetime.now(), 'company_id': self.env.company.id}
        self.env['fitness.instructor.attendance'].sudo().create(vals)

        action = {
            'type': 'ir.actions.act_window',
            'name': 'Instructor Attendance',
            'view_mode': 'form',
            'res_model': 'fitness.instructor.attendance',
            'views': [(False, 'tree')],
            'target': 'current',
        }
        return action
