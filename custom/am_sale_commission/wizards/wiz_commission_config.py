from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizCommissionConfig(models.TransientModel):
    _name = 'wiz.commission.config'
    _description = 'Wizard for Commission Configuration'

    name = fields.Char('Name', default='Commission Configuration')

    # Commission percentages for consultants
    achieved = fields.Float('Achieved Commission (%)', help='Consultant: Percentage of commission for achieved sales')
    base = fields.Float('Base Commission (%)', help='Consultant: Percentage of commission for base sales')

    # Commission ranges for spa and body therapists
    range_service_commission_spa = fields.Float('Range Service Commission Spa Therapist (S$)', help='Spa Therapist: Min for service provided for eligibility to % commission')
    range_service_commission_body = fields.Float('Range Service Commission Body Therapist (S$)', help='Body Therapist: Min for service provided for eligibility to % commission')
    range_base_service_commission = fields.Float('Base Service Commission (%)', help='Spa/Body Therapist: commission on service provided if the minimum is achieved')
    range_additional_service_commission = fields.Float('Additional Service Commission (%)', help='Spa/Body Therapist: Additional commission on service provided if branch sales target on package is achieved')

    sale_referral_spa_ids = fields.One2many('wiz.config.spa.referral', 'config_id', string='Sale Referral Spa', help='Spa Therapist: Sale referral configuration for sales of spa pacakges')

    product_commission = fields.Float('Product Commission Base (%)', help='Base commission for product sales')
    additional_product_commission = fields.Float('Additional Product Commission (%)', help='Additional Commission for product sales when branch target is achieved')

    no_value = fields.Boolean('Please Save')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)

        # Fetching configuration parameters for consultants
        res['achieved'] = float(self.env['ir.config_parameter'].sudo().get_param('am_sale_commission.achieved', default='0'))
        res['base'] = float(self.env['ir.config_parameter'].sudo().get_param('am_sale_commission.base', default='0'))

        # Fetching configuration parameters for spa and body therapists
        # Product Commission
        base_product_commission_id = self.env['commission.config'].search([('name', '=', 'am_sale_commission.base_product_commission')], limit=1, order='id desc')
        additional_product_commission_id = self.env['commission.config'].search([('name', '=', 'am_sale_commission.additional_product_commission')], limit=1, order='id desc')
        res['product_commission'] = base_product_commission_id and base_product_commission_id.value_percent or 7.0
        res['additional_product_commission'] = additional_product_commission_id and additional_product_commission_id.value_percent or 3.0

        # Service Commission
        res['range_service_commission_spa'] = float(self.env['ir.config_parameter'].sudo().get_param('am_sale_commission.range_service_spa', default='1000'))
        res['range_service_commission_body'] = float(self.env['ir.config_parameter'].sudo().get_param('am_sale_commission.range_service_body', default='1200'))
        res['range_base_service_commission'] = float(self.env['ir.config_parameter'].sudo().get_param('am_sale_commission.range_base_commission', default='20'))
        res['range_additional_service_commission'] = float(self.env['ir.config_parameter'].sudo().get_param('am_sale_commission.range_additional_commission', default='10'))

        # Sale Referral
        range_code_lst = [('am_sale_commission.range_sale_referral_spa_01', [0, 19999, 0.5]),
                          ('am_sale_commission.range_sale_referral_spa_02', [20000, 29999, 0.65]),
                          ('am_sale_commission.range_sale_referral_spa_03', [30000, 100000, 0.8])]
        line_vals = []
        seq = 1
        no_value = False
        for code in range_code_lst:
            range_id = self.env['commission.config'].search([('name', '=', code[0])], limit=1)
            if not range_id:
                no_value = True

            name = code[0]

            range_min = range_id and range_id.range_minimum or code[1][0]
            range_max = range_id and range_id.range_maximum or code[1][1]
            range_value = range_id and range_id.value_percent or code[1][2]
            line_vals.append((0, 0, {
                'code': name,
                'minimum': range_min,
                'maximum': range_max,
                'value': range_value,
                'sequence': seq,  # Default sequence, can be adjusted later
            }))
            seq += 1
        res['sale_referral_spa_ids'] = line_vals
        res['no_value'] = no_value

        return res

    def action_update(self):
        """Update the commission configuration based on user input."""
        if self.achieved < 0 or self.base < 0:
            raise UserError("Commission percentages cannot be negative.")

        # Update the configuration parameters
        self.env['ir.config_parameter'].sudo().set_param('am_sale_commission.achieved', self.achieved)
        self.env['ir.config_parameter'].sudo().set_param('am_sale_commission.base', self.base)

        self.env['ir.config_parameter'].sudo().set_param('am_sale_commission.range_service_spa', self.range_service_commission_spa)
        self.env['ir.config_parameter'].sudo().set_param('am_sale_commission.range_service_body', self.range_service_commission_body)
        self.env['ir.config_parameter'].sudo().set_param('am_sale_commission.range_base_commission', self.range_base_service_commission)
        self.env['ir.config_parameter'].sudo().set_param('am_sale_commission.range_additional_commission', self.range_additional_service_commission)


        # Update or create the commission configuration records
        commission_config_ids = self.env['commission.config'].search([])

        # Product Commission for Spa and Body Therapists
        base_product_commission = commission_config_ids.filtered(lambda x: x.name == 'am_sale_commission.base_product_commission')
        additional_product_commission = commission_config_ids.filtered(lambda x: x.name == 'am_sale_commission.additional_product_commission')
        vals = {
            'name': 'am_sale_commission.base_product_commission',
            'range_minimum': 0.0,
            'range_maximum': 1000000.0,  # Arbitrary large value
            'value_percent': self.product_commission,
        }
        if base_product_commission:
            base_product_commission.write(vals)
        else:
            self.env['commission.config'].create(vals)
        vals = {
            'name': 'am_sale_commission.additional_product_commission',
            'range_minimum': 0.0,
            'range_maximum': 1000000.0,  # Arbitrary large value
            'value_percent': self.additional_product_commission,
        }
        if additional_product_commission:
            additional_product_commission.write(vals)
        else:
            self.env['commission.config'].create(vals)

        # Sale Referral for Spa
        for referral in self.sale_referral_spa_ids:
            if referral.code:
                commission_config = commission_config_ids.filtered(lambda x: x.name == referral.code)
                vals = {
                    'name': referral.code,
                    'range_minimum': referral.minimum,
                    'range_maximum': referral.maximum,
                    'value_percent': referral.value,
                }

                if commission_config:
                    commission_config.write(vals)
                else:
                    self.env['commission.config'].create(vals)
        self.no_value = False
        return {'type': 'ir.actions.act_window_close'}


class WizConfigSpaReferral(models.TransientModel):
    _name = 'wiz.config.spa.referral'
    _description = 'Wizard for Spa Referral Configuration'
    _order = 'sequence, code'

    config_id = fields.Many2one('wiz.commission.config', string='Commission Configuration')
    code = fields.Char('Code')
    minimum = fields.Float('Range Minimum')
    maximum = fields.Float('Range Maximum')
    value = fields.Float('Value (%)')
    sequence = fields.Integer('Sequence', default=10, help='Order of the referral configuration')
