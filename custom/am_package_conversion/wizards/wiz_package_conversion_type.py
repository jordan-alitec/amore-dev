from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizPackageConversionType(models.TransientModel):
    _name = 'wiz.package.conversion.type'
    _description = 'Select Package Conversion Type'

    credit_package_id = fields.Many2one('credit.package', 'Credit Package')
    service_package_id = fields.Many2one('service.package', 'Service Package')
    current_type = fields.Selection([('credit', 'Credit Package'),
                                     ('service', 'Service Package')], string='Current Type', required=True)
    conversion_type = fields.Selection([('same', 'Same Type'),
                                        ('other', 'Other Type')], string='Conversion Type', required=True, default='same')
    description = fields.Text('Description', compute='_compute_values')
    converted_amount = fields.Float('Converted Amount', compute='_compute_values')

    top_up = fields.Boolean('Top Up', default=False)
    top_up_allowed = fields.Boolean('Top Up Allowed', compute='_compute_top_up_allowed')
    top_up_msg = fields.Text('Top Up Message', compute='_compute_top_up_allowed')

    def _compute_top_up_allowed(self):
        for rec in self:
            if rec.current_type == 'service':
                rec.top_up_allowed = False
                rec.top_up_msg = False
            else:
                conversion_max = float(self.env['ir.config_parameter'].sudo().get_param('am_package_conversion.top_up_allowed', '80'))
                converted_amount = self.env['package.conversion']._calculate_conversion(rec.credit_package_id, False, 'credit', 'other')
                rec.top_up_allowed = converted_amount <= conversion_max
                rec.top_up_msg = not rec.top_up_allowed and f'Top up is not allowed. The maximum conversion amount for a top up is {conversion_max}.' or False

    @api.depends('credit_package_id', 'service_package_id', 'conversion_type')
    def _compute_values(self):
        for rec in self:
            if rec.conversion_type == 'same':
                msg = self.current_type == 'service' and 'Service' or 'Credit'
                rec.description = f'Convert to another {msg} package'
            else:
                msg = self.current_type == 'service' and 'Credit' or 'Service'
                rec.description = f'Convert to a new {msg} package'

            amount = self.env['package.conversion']._calculate_conversion(rec.credit_package_id,
                                                                          rec.service_package_id, rec.current_type,
                                                                          rec.conversion_type)
            rec.converted_amount = amount


    def _normal_conversion(self):
        """
        Create a package conversion record for a normal conversion (as opposed to a top up conversion)
        """
        self.ensure_one()
        # Create the package conversion record
        package_id = self.current_type == 'service' and self.service_package_id or self.credit_package_id
        package_type_name = self.current_type == 'service' and 'service_package_id' or 'credit_package_id'
        target_type = self.conversion_type == 'same' and self.current_type or self.current_type == 'service' and 'credit' or 'service'
        vals = {
            'partner_id': package_id.partner_id.id,
            package_type_name: package_id.id,
            'type': self.current_type,
            'to_use_with': target_type,
            'amount': self.converted_amount,
        }

        if self.current_type == 'credit':
            vals['package_amount'] = package_id.amount
            vals['package_free_credit'] = package_id.free_credit
            vals['package_unamortized_amount'] = package_id.unamortized_amount

        if self.current_type == 'service':
            if package_id.parent_package_id or package_id.sub_package_id:
                main_package_id = package_id.parent_package_id or package_id
                related_package_id = package_id.parent_package_id or package_id.sub_package_id
                vals['related_service_package_id'] = related_package_id.id
                vals['package_amount'] = main_package_id.unamortized_amount
            else:
                vals['package_amount'] = package_id.unamortized_amount

        conversion_pack_id = self.env['package.conversion'].create(vals)
        return conversion_pack_id

    def _top_up_conversion(self):
        """
        Create a package conversion record for a top up conversion
        """
        self.ensure_one()
        package_id = self.credit_package_id
        package_type_name = 'credit_package_id'
        target_type = 'service'
        converted_amount = self.env['package.conversion']._calculate_conversion(package_id, False, 'credit', 'other')
        vals = {
            'partner_id': package_id.partner_id.id,
            package_type_name: package_id.id,
            'type': self.current_type,
            'to_use_with': target_type,
            'amount': converted_amount,
            'package_amount': package_id.amount,
            'package_free_credit': package_id.free_credit,
            'package_unamortized_amount': package_id.unamortized_amount,
            'top_up': True,
        }
        conversion_pack_id = self.env['package.conversion'].create(vals)
        return conversion_pack_id

    def action_confirm(self):
        self.ensure_one()
        conversion_pack_id = not self.top_up and self._normal_conversion() or self._top_up_conversion()

        # Return the action to show the created package conversion record
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Package Conversion',
            'view_mode': 'form',
            'res_model': 'package.conversion',
            'views': [(False, 'form')],
            'target': 'current',
            'res_id': conversion_pack_id.id,
        }
        return action


