from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError, AccessError


def _auth_override_user(user, env):
    """True if this user may complete instructor check-in for someone else (help check-in)."""
    if not user:
        return False
    if user.has_group('base.group_system'):
        return True
    if user.has_group('am_master.group_admin'):
        return True
    if user.has_group('am_master.group_area_manager'):
        return True
    if user.has_group('am_master.group_branch_manager'):
        return True
    cap = env.ref('am_view_access.cap_fitness_booking_override', raise_if_not_found=False)
    if cap and user.has_group('am_view_access.cap_fitness_booking_override'):
        return True
    return False


class WizInstructorRegistrationAuthenticate(models.TransientModel):
    _name = 'wiz.instructor.registration.authenticate'
    _description = 'Instructor Registration Authenticate'

    class_schedule_id = fields.Many2one('class.schedule', 'Class Schedule', readonly=True)
    # Store id + label only: Many2one(hr.employee) forces a read that can hit hr.employee.public ACL
    # for roles without HR access (e.g. wellness therapist).
    expected_employee_id = fields.Integer(string='Expected Instructor ID', readonly=True)
    expected_instructor_display = fields.Char(string='Expected Instructor', readonly=True)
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
        self.ensure_one()
        if not self.expected_employee_id:
            raise UserError('No instructor is set for this schedule')

        if not self.badge or not self.password:
            raise ValidationError('Please enter both Staff ID and Password')

        employee = self._search_employee_by_badge(self.badge)

        if not employee.user_id:
            raise ValidationError('Incorrect Staff ID or password')

        user = employee.user_id
        try:
            user.with_user(user)._check_credentials(self.password, {'interactive': True})
        except Exception:
            raise ValidationError('Incorrect Staff ID or password')

        class_schedule = self.class_schedule_id
        check_in_employee = False
        if not class_schedule:
            raise ValidationError('Class schedule not found')

        if class_schedule.replacement_instructor_id:
            check_in_employee = class_schedule.replacement_instructor_id
            if employee.id != class_schedule.replacement_instructor_id.id:
                if not _auth_override_user(user, self.env):
                    raise AccessError(
                        'Only the replacement instructor, or branch manager and above, '
                        'may complete this check-in.'
                    )
        else:
            check_in_employee = class_schedule.instructor_id
            if employee.id != self.expected_employee_id:
                if not _auth_override_user(user, self.env):
                    raise AccessError(
                        'Only the assigned instructor, or branch manager and above, '
                        'may complete this check-in.'
                    )

        target_company = (
            class_schedule.company_id
            if class_schedule.company_id
            else self.env.company
        )
        if target_company.id not in user.company_ids.ids:
            raise AccessError('You are not allowed to complete this class')

        self.class_schedule_id._create_instructor_attendance(employee=check_in_employee)
        self.class_schedule_id._action_mark_class_complete()

        return {'type': 'ir.actions.act_window_close'}
