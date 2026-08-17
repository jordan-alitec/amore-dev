from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError, AccessError


class WizBookingForfeitedAuthenticate(models.TransientModel):
    _name = 'wiz.booking.forfeited.authenticate'
    _description = 'Booking Forfeited Authentication'

    class_schedule_id = fields.Many2one('class.schedule', 'Class Schedule', readonly=True)
    badge = fields.Char('Staff ID', required=True)
    password = fields.Char('Password', required=True)

    @api.model
    def _search_employee_by_badge(self, badge):
        """Search for employee by badge; company is not filtered on the employee record."""
        employee = self.env['hr.employee'].sudo().search([
            ('barcode', '=', badge),
        ])
        if not employee:
            raise ValidationError('Incorrect Staff ID or password')
        if len(employee) > 1:
            raise ValidationError('Multiple employees found with the same Staff ID')
        return employee[0]

    def action_authenticate(self):
        """Authenticate and set booking to forfeited"""
        self.ensure_one()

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

        ctx = self.env.context or {}
        booking_id = ctx.get('set_forfeited_booking_id')
        if not booking_id:
            raise ValidationError('Invalid booking context')

        booking = self.env['class.booking'].browse(booking_id)
        if not booking.exists():
            raise ValidationError('Booking not found')

        if booking.class_schedule_id.id != self.class_schedule_id.id:
            raise ValidationError('Invalid booking or schedule context')

        if not self.env['class.booking']._can_user_forfeit_no_show(user=user):
            raise AccessError(
                'Only branch managers and above may set a booking to NO SHOW (forfeited).'
            )

        target_company = (
            booking.class_schedule_id.company_id
            if booking.class_schedule_id and booking.class_schedule_id.company_id
            else self.env.company
        )
        if target_company.id not in user.company_ids.ids:
            raise AccessError('You are not allowed to set this booking to forfeited')

        result = booking.set_forfeited(user=employee.name)

        if not result:
            raise UserError('Failed to set booking to forfeited')
