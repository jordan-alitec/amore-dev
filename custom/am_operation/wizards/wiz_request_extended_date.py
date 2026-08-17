from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import datetime
import logging

_logger = logging.getLogger(__name__)


class WizRequestExtendedDate(models.TransientModel):
    _name = 'wiz.request.extended.date'
    _description = 'Wiz to enter the Extended Date'

    credit_package_id = fields.Many2one('credit.package', 'Credit Package')
    service_package_id = fields.Many2one('service.package', 'Service Package')
    current_expiry_date = fields.Date('Current Expiry Date')
    show_additional_days = fields.Boolean('Show Additional Days')
    additional_days = fields.Integer('Additional Days')
    extended_date = fields.Date('Extended Date')
    reason = fields.Text('Reason')

    @api.onchange('additional_days')
    def _onchange_additional_days(self):
        if self.additional_days and self.current_expiry_date:
            self.extended_date = self.current_expiry_date + datetime.timedelta(days=self.additional_days)
        else:
            self.extended_date = False

    def action_confirm(self):
        if not self.extended_date:
            raise UserError('Please enter extended date')
        if self.current_expiry_date and self.current_expiry_date >= self.extended_date:
            raise UserError('The extended date must be after the current expiry date')
        if self.extended_date < fields.Date.today():
            raise UserError('The extended date must be in the future')

        if self.credit_package_id:
            self.credit_package_id.extend_package(self.extended_date, self.reason)

        if self.service_package_id:
            self.service_package_id.extend_package(self.extended_date, self.reason)

        return