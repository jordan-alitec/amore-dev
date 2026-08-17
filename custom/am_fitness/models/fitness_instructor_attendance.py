from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class FitnessInstructorAttendance(models.Model):
    _name = 'fitness.instructor.attendance'
    _description = 'Fitness Instructor Attendance'
    _rec_name = 'employee_id'
    _order = 'check_in desc'

    employee_id = fields.Many2one('hr.employee', string='Instructor', required=True)
    check_in = fields.Datetime(string='Check In', required=True)
    class_schedule_id = fields.One2many('class.schedule', 'instructor_attendance_id', string='Class Schedule')
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company)

    def open_class_schedule(self):
        records = self.class_schedule_id
        if len(records) == 1:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Class Schedule',
                'res_model': 'class.schedule',
                'view_mode': 'form',
                'res_id': records.id,
            }
        elif len(records) == 0:
            raise UserError('No class schedule found for this instructor attendance')
        else:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Class Schedule',
                'res_model': 'class.schedule',
                'view_mode': 'tree,form',
                'domain': [('id', 'in', records.ids)],
            }