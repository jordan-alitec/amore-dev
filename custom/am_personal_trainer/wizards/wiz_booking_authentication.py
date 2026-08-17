from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizBookingAuthentication(models.TransientModel):
    _name = 'wiz.booking.authentication'
    _description = 'Booking Creation Authentication'

    badge = fields.Char('Staff ID', required=True)
    password = fields.Char('Password', required=True)
    datetime_start = fields.Datetime('Start DateTime', readonly=True)
    datetime_end = fields.Datetime('End DateTime', readonly=True)
    trainer_id = fields.Many2one('hr.employee', 'Trainer', readonly=True)
    partner_id = fields.Many2one('res.partner', 'Member', readonly=True)

    @api.model
    def _search_employee_by_badge(self, badge):
        """Search employee by Staff ID"""
        employee = self.env['hr.employee'].sudo().search([('barcode', '=', badge)])
        if not employee:
            raise ValidationError('Incorrect Staff ID or password')
        if len(employee) > 1:
            raise ValidationError('Multiple employees found with this Staff ID')
        return employee[0]

    def action_authenticate_and_create(self):
        """Authenticate employee and open booking form with authenticated employee and default values"""
        self.ensure_one()
        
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

        if self.env.company.id not in user.company_ids.ids:
            raise AccessError(
                'Your user account does not have access to this branch.'
            )

        # Prepare context with authenticated employee and all booking data as defaults
        context = {
            'default_created_by_employee_id': employee.id,
        }
        
        # Add datetime values if available
        if self.datetime_start:
            context['default_datetime_start'] = self.datetime_start
        if self.datetime_end:
            context['default_datetime_end'] = self.datetime_end
        
        # Add trainer if available
        if self.trainer_id:
            context['default_trainer_id'] = self.trainer_id.id
        
        # Add partner if available
        if self.partner_id:
            context['default_partner_id'] = self.partner_id.id

        # Open the booking form with authenticated employee and default values in context
        # This allows user to fill required fields before creating
        return {
            'type': 'ir.actions.act_window',
            'name': 'Trainer Booking',
            'res_model': 'trainer.booking',
            'view_mode': 'form',
            'target': 'new',
            'context': context,
        }

