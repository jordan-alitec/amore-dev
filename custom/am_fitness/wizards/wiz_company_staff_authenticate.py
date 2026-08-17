from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)

class WizCompanyStaffAuthenticate(models.TransientModel):
    _name = 'wiz.company.booking.show.authenticate'
    _description = 'Company Staff Authentication'

    class_schedule_id = fields.Many2one('class.schedule', 'Class Schedule', readonly=True)
    badge = fields.Char('Staff ID', required=True)
    password = fields.Char('Password', required=True)

    @api.model
    def _search_employee_by_badge(self, badge):
        """Search for employee by badge; company is not filtered on the employee record."""
        employee = self.env['hr.employee'].sudo().search([('barcode', '=', badge)])
        if not employee:
            raise ValidationError('Incorrect Staff ID or password')
        if len(employee) > 1:
            raise ValidationError('Multiple employees found with the same Staff ID')
        return employee[0]

    def action_authenticate(self):
        """Authenticate any company staff member"""
        self.ensure_one()
        
        if not self.badge or not self.password:
            raise ValidationError('Please enter both Staff ID and Password')

        employee = self._search_employee_by_badge(self.badge)
        
        
        if not employee.user_id:
            raise ValidationError('Incorrect Staff ID or passwords')

   
        user = employee.user_id
        try:
            user.with_user(user)._check_credentials(self.password, {'interactive': True})
        except Exception as e:
           
            raise ValidationError('Incorrect Staff ID or password')

        if not self.env['class.booking']._can_user_front_desk_class_booking(user=user):
            raise AccessError(
                'Only front desk staff and above may mark a booking as Show Up.'
            )

        target_company = (
            self.class_schedule_id.company_id
            if self.class_schedule_id and self.class_schedule_id.company_id
            else self.env.company
        )
        if target_company.id not in user.company_ids.ids:
            raise AccessError(
                'You are not allowed to perform this action for this branch.'
            )

        # Perform action based on context flags
        ctx = self.env.context or {}
        
        # Case 1: set a single booking to show_up
        booking_id = ctx.get('set_show_up_booking_id')
        if booking_id:
            booking = self.env['class.booking'].browse(booking_id)
            if not booking or booking.class_schedule_id.id != self.class_schedule_id.id:
                raise ValidationError('Invalid booking or schedule context')
            if booking.state != 'booked':
                raise UserError('You can only set a booking to show up if it is booked')
            booking._mark_member_show_up(check_in_by=user.name)

        # Default: just close
        return {'type': 'ir.actions.act_window_close'}
