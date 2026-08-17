from odoo import api, fields, models
from odoo.exceptions import ValidationError
import logging

_logger = logging.getLogger(__name__)


class WizBookingLimitConfig(models.TransientModel):
    _name = 'wiz.booking.limit.config'
    _description = 'Booking Limit Configuration Wizard'

    current_limit = fields.Integer(
        'Current Limit',
        readonly=True,
        help='Current maximum active bookings limit (global across all companies).'
    )
    new_limit = fields.Integer(
        'New Limit',
        required=True,
        help='New maximum active bookings limit (minimum: 1, global across all companies).'
    )

    @api.model
    def _get_global_limit(self):
        """Helper to read the global limit from ir.config_parameter."""
        param_key = 'am_fitness.max_active_bookings'
        default_limit = 10
        icp = self.env['ir.config_parameter'].sudo()
        value = icp.get_param(param_key)
        try:
            return int(value) if value is not None else default_limit
        except (TypeError, ValueError):
            return default_limit

    @api.model
    def default_get(self, fields_list):
        """Populate current and new limits from the global configuration."""
        res = super(WizBookingLimitConfig, self).default_get(fields_list)
        limit = self._get_global_limit()
        if 'current_limit' in fields_list:
            res.setdefault('current_limit', limit)
        if 'new_limit' in fields_list:
            res.setdefault('new_limit', limit)
        return res

    @api.constrains('new_limit')
    def _check_new_limit(self):
        """Validate that new limit is positive"""
        for record in self:
            if record.new_limit <= 0:
                raise ValidationError('Booking limit must be greater than 0.')

    def action_update_limit(self):
        """Update the global booking limit stored in ir.config_parameter."""
        self.ensure_one()
        param_key = 'am_fitness.max_active_bookings'
        self.env['ir.config_parameter'].sudo().set_param(param_key, str(self.new_limit))
        
        # # Show success message
        # return {
        #     'type': 'ir.actions.client',
        #     'tag': 'display_notification',
        #     'params': {
        #         'title': 'Success',
        #         'message': f'Booking limit updated to {self.new_limit} for {self.company_id.name}',
        #         'type': 'success',
        #         'sticky': False,
        #     }
        # }

    def action_reset_to_default(self):
        """Reset the booking limit to default value (10)"""
        self.ensure_one()
        
        if not self.company_id:
            raise ValidationError('Please select a company.')
        
        self.new_limit = 10
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'wiz.booking.limit.config',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }
