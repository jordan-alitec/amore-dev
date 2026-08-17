from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizClassScheduleEditAuthenticate(models.TransientModel):
    _name = 'wiz.class.schedule.edit.authenticate'
    _description = 'Class Schedule Edit Authenticate'

    class_schedule_id = fields.Many2one('class.schedule', 'Class Schedule', readonly=True, required=True)
    employee_id = fields.Many2one('hr.employee', 'Current User')
    badge = fields.Char('Staff ID', required=True)
    password = fields.Char('Password', required=True)

    @api.model
    def _search_employee_by_badge(self, badge):
        employee = self.env['hr.employee'].sudo().search([('barcode', '=', badge)])
        if not employee:
            raise ValidationError('Incorrect Staff ID or password')
        if len(employee) > 1:
            raise ValidationError('Multiple employees found')
        return employee[0]

    def action_authenticate(self):
        """
        Authenticate employee and open edit wizard
        """
        self.ensure_one()
        if not self.class_schedule_id:
            raise UserError('Class schedule not found')

        if not self.badge or not self.password:
            raise ValidationError('Please enter both Staff ID and Password')

        # Step 1: Authenticate employee badge and password
        employee = self._search_employee_by_badge(self.badge)
        
        if not employee.user_id:
            raise ValidationError('Incorrect Staff ID or password')

        user = employee.user_id
        try:
            user.with_user(user)._check_credentials(self.password, {'interactive': True})
        except Exception:
            raise ValidationError('Incorrect Staff ID or password')

        self.employee_id = employee

        if not user.has_group('base.group_user'):
            raise AccessError('Only employees can edit class schedules')

        schedule = self.class_schedule_id
        if schedule.company_id.id not in user.company_ids.ids:
            raise AccessError('You are not allowed to edit this class schedule')

        if not self.env['class.schedule']._can_user_edit_class_schedule_structure(user=user):
            raise AccessError(
                'Only supervisor and above may edit class schedule details '
                '(class, time, studio, instructor, booking limit).'
            )

        return self._call_edit_wizard()

    def _call_edit_wizard(self):
        """
        Prepare the vals and call the edit wizard
        """
        schedule = self.class_schedule_id
        vals = {
            'class_schedule_id': schedule.id,
            'employee_id': self.employee_id.id,
            'booking_limit': schedule.booking_limit,
            'studio_id': schedule.studio_id.id,
            'instructor_id': schedule.instructor_id.id,
            'replacement_instructor_id': schedule.replacement_instructor_id.id,
            'start_datetime': schedule.start_datetime,
            'end_datetime': schedule.end_datetime,
            'class_id': schedule.class_id.id,
            'class_period_type': schedule.class_period_type,
        }

        odoobot = self.env.ref('base.user_root')
        wiz_id = self.env['wiz.edit.class.schedule'].with_user(odoobot).create(vals)

        return {
            'type': 'ir.actions.act_window',
            'name': 'Edit Class Schedule',
            'res_model': 'wiz.edit.class.schedule',
            'res_id': wiz_id.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def cancel(self):
        return {'type': 'ir.actions.act_window_close', 'special': 'cancel'}

