from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
from datetime import datetime, timedelta
import logging

_logger = logging.getLogger(__name__)
SGTZ = 8

class GymUsage(models.Model):
    _name = 'gym.usage'
    _description = 'Gym Usage'
    _rec_name = 'id'

    partner_id = fields.Many2one('res.partner', 'Member', required=True)
    service_package_id = fields.Many2one('service.package', 'Service Package')
    package_usage_id = fields.Many2one('package.usage', 'Package Usage')
    state = fields.Selection([('used', 'Used'), ('cancelled', 'Cancelled')], string='Status', default='used')
    company_id = fields.Many2one('res.company', 'Branch', default=lambda self: self.env.company)

    @api.model_create_multi
    def create(self, vals_list):
        """
        A gym usage record is immediately created at stage == used. So we need to immediately check if the member has a valid gym package.
        and create a package usage
        """
        for vals in vals_list:
            partner = vals.get('partner_id')
            if not partner:
                raise UserError("Partner ID is required to create a gym usage record.")

        records = super(GymUsage, self).create(vals_list)

        for res_id, vals in zip(records, vals_list):
            partner = vals.get('partner_id')
            partner_id = self.env['res.partner'].browse(partner)
            usage_datetime = self.env.context.get(
                'am_fitness_gym_usage_at'
            ) or fields.Datetime.now()
            usage_datetime = fields.Datetime.to_datetime(usage_datetime)
            today = (usage_datetime + timedelta(hours=SGTZ)).date()
            allow_entry = partner_id.has_valid_gym_package(booking_date=today, peak_periods=False)
            if not allow_entry:
                raise UserError("The member does not have a valid gym package for today.")

            service_dct = partner_id.get_single_gym_package(
                booking_date=usage_datetime
            )
            service_package = service_dct.get('id', False)
            service_package_id = service_package and self.env['service.package'].browse(service_package) or False
            if not service_package_id:
                raise UserError("The member does not have a valid gym package.")

            package_usage_id = service_package_id.get_same_day_package_usage(
                deduction_datetime=usage_datetime
            )
            if package_usage_id.state != 'used':
                package_usage_id.button_confirm()

            company_code = vals.get('company_id', False)
            if company_code and not package_usage_id.company_code:
                package_usage_id.company_code = company_code

            res_id.write({
                'service_package_id': service_package_id.id,
                'package_usage_id': package_usage_id.id,
            })
            if self.env.context.get('am_fitness_gym_usage_at'):
                self.env.cr.execute(
                    'UPDATE gym_usage SET create_date = %s WHERE id = %s',
                    [usage_datetime, res_id.id],
                )
                res_id.invalidate_recordset(['create_date'])

        return records

    def button_cancel(self):
        """Cancel the gym usage record."""
        for record in self:
            if record.state == 'used':
                record.state = 'cancelled'
                package_usage_id = record.package_usage_id
                package_usage_id.button_cancel()
            else:
                raise UserError("This gym usage is already cancelled.")
