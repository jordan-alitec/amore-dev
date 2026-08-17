from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError, AccessDenied
import logging

_logger = logging.getLogger(__name__)


class WizDeductorVerify(models.TransientModel):
    _name = 'wiz.deductor.verify'
    _description = 'Wizard to select deductor'

    therapy_id = fields.Many2one('therapy.order', string='Therapy')
    badge = fields.Char(string='Staff ID')
    deductor_id = fields.Many2one('hr.employee', 'Employee')
    pwd = fields.Char(string='Password')
    has_multiple_combo = fields.Boolean('Has Multiple Combo')

    @api.model
    def _search_employee_by_badge(self, badge):
        employees = self.env['hr.employee'].sudo().search([('barcode', '=', badge)])

        if not employees:
            raise ValidationError('Incorrect Staff ID or password')
        if len(employees) > 1:
            raise ValidationError('Multiple employees found')

        return employees[0]

    def button_deductor_verify(self):
        self.ensure_one()
        employee = self._search_employee_by_badge(self.badge)
        if not employee.user_id:
            raise ValidationError('Incorrect Staff ID or password')
        user = employee.user_id
        try:
            user.with_user(user)._check_credentials(self.pwd, {'interactive': True})
        except Exception:
            raise ValidationError('Incorrect Staff ID or password')
        self.deductor_id = employee

        # self._check_out_form()
        has_multiple_combo = self._check_multiple_combo_package()
        if not has_multiple_combo:
            return self.deduction_confirm()

        else:
            self.has_multiple_combo = True
            return {
                'name': 'Deduction Confirm',
                'type': 'ir.actions.act_window',
                'view_mode': 'form',
                'res_model': self._name,
                'res_id': self.id,
                'target': 'new',
            }

    def deduction_confirm(self):
        self.ensure_one()
        vals = {
            'deductor_id': self.deductor_id.id,
            'deduction_date': fields.Datetime.now(),
            'state': 'confirm',
            'ready_for_deduction': False,
        }
        self.therapy_id.write(vals)
        self.therapy_id.action_after_deductor_verify()

    def _check_multiple_combo_package(self):
        self.ensure_one()
        therapy_id = self.therapy_id
        line_combo_ids = therapy_id.deduction_line_ids.filtered(lambda x: x.combo_package_id)
        combo_ids = line_combo_ids.mapped('combo_package_id')
        if len(combo_ids) > 1:
            return True
        return False

    def _check_out_form(self):
        self.ensure_one()
        service_booking_ids = self.env['service.booking'].search([('therapy_order_id', '=', self.therapy_id.id)])
        service_booking_id = len(service_booking_ids) > 0 and service_booking_ids[0] or False
        check_in_form_ids = service_booking_id and self.env['wellness.in.form'].search([('service_booking_id', '=', service_booking_id.id), ('state', '=', 'checked_in')]) or []
        check_in_form_id = len(check_in_form_ids) > 0 and check_in_form_ids[0] or False
        if check_in_form_id:
            check_in_form_id.write({'check_out_datetime': fields.Datetime.now(), 'state': 'checked_out'})
        return


