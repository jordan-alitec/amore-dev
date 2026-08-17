from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizTrainerAttendanceRegistration(models.TransientModel):
    _name = 'wiz.trainer.attendance.registration'
    _description = 'Trainer Attendance Registration'

    trainer_booking_id = fields.Many2one('trainer.booking', 'Trainer Booking', readonly=True)
    expected_trainer_id = fields.Many2one('hr.employee', 'Expected Trainer', readonly=True)
    badge = fields.Char('Staff ID')
    password = fields.Char('Password')

    @api.model
    def _search_employee_by_badge(self, badge):
        """Search employee by Staff ID"""
        employee = self.env['hr.employee'].sudo().search([('barcode', '=', badge)])
        if not employee:
            raise ValidationError('Incorrect Staff ID or password')
        if len(employee) > 1:
            raise ValidationError('Multiple employees found with this Staff ID')
        return employee[0]

    def action_authenticate_and_complete(self):
        """Authenticate trainer and mark booking as complete"""
        self.ensure_one()
        
        if not self.expected_trainer_id:
            raise UserError('No trainer is set for this booking')

        # Search employee by badge
        employee = self._search_employee_by_badge(self.badge)
        
        # Verify the badge belongs to the expected trainer
        if employee != self.expected_trainer_id:
            raise AccessError('This badge must be provided by the assigned trainer')

        # Verify employee has user account
        if not employee.user_id:
            raise ValidationError('Incorrect Staff ID or password')

        # Authenticate password
        user = employee.user_id
        try:
            user.with_user(user)._check_credentials(self.password, {'interactive': True})
        except Exception:
            raise ValidationError('Incorrect Staff ID or password')

        booking = self.trainer_booking_id
        target_company = (
            booking.company_id
            if booking and booking.company_id
            else self.env.company
        )
        if target_company.id not in user.company_ids.ids:
            raise AccessError(
                'You are not allowed to complete bookings for this branch.'
            )

        # Mark booking as complete
        if self.trainer_booking_id.state not in ['book', 'checked_in']:
            raise UserError('You can only complete a booking that is confirmed or checked in')
            
        self.trainer_booking_id.trainer_checkin_time = fields.Datetime.now()
      
        
        # Create package usage if not already created (Temporary disabled as it need to check both member and trainer check in)
        # self._create_package_usage_if_needed()
        
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }


