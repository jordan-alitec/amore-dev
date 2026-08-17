from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)



def _auth_override_user(user, env):
    return user.has_group('am_master.group_branch_manager') or (
        env.ref('am_view_access.cap_fitness_booking_override', raise_if_not_found=False)
        and user.has_group('am_view_access.cap_fitness_booking_override')
    )

class WizEditAuthentication(models.TransientModel):
    _name = 'wiz.edit.authentication'
    _description = 'Edit Booking Authentication'

    badge = fields.Char('Staff ID', required=True)
    password = fields.Char('Password', required=True)
    booking_id = fields.Many2one('trainer.booking', 'Booking', readonly=True, required=True)

    @api.model
    def _search_employee_by_badge(self, badge):
        """Search employee by Staff ID"""
        employee = self.env['hr.employee'].sudo().search([('barcode', '=', badge)])
        if not employee:
            raise ValidationError('Incorrect Staff ID or password')
        if len(employee) > 1:
            raise ValidationError('Multiple employees found with this Staff ID')
        return employee[0]

    def action_authenticate_and_edit(self):
        """Authenticate employee and open booking form for editing"""
        self.ensure_one()
        
        # Get the booking record
        booking = self.booking_id
        if not booking:
            raise ValidationError('Booking not found')
        
        # Search employee by badge
        employee = self._search_employee_by_badge(self.badge)
        
        # Verify employee has user account
        if not employee.user_id:
            raise ValidationError('Incorrect Staff ID or password')

        # Authenticate password
        user = employee.user_id
        try:
            user.with_user(user)._check_credentials(self.password, {'interactive': True})
        except Exception:
            raise ValidationError('Incorrect Staff ID or password')

        target_company = (
            booking.company_id
            if booking.company_id
            else self.env.company
        )
        if target_company.id not in user.company_ids.ids:
            raise AccessError(
                'You are not allowed to edit bookings for this branch.'
            )

        # Check if user is branch manager or the trainer themselves
        is_branch_manager = _auth_override_user(user, self.env)
        is_trainer = booking.trainer_id and booking.trainer_id.user_id and booking.trainer_id.user_id.id == user.id
        
        if not (is_branch_manager or is_trainer):
            raise AccessError('Only branch manager or the trainer themselves can edit this booking')

        # Open the booking form for editing
        return {
            'type': 'ir.actions.act_window',
            'name': 'Edit Trainer Booking',
            'res_model': 'trainer.booking',
            'res_id': booking.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
        }

