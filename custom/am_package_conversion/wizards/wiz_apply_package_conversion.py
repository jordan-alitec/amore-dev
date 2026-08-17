from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)

CONVERT_MIN = 500


class WizApplyPackageConversion(models.TransientModel):
    _name = 'wiz.apply.package.conversion'
    _description = 'Apply Package Conversion'

    sale_id = fields.Many2one('sale.order', string='Sale Order')
    line_ids = fields.One2many('wiz.apply.package.conversion.line', 'wiz_id', string='Lines')

    def action_apply_conversion(self):
        self.ensure_one()
        for l in self.line_ids.filtered(lambda r: r.selected):
            package_conversion_id = l.package_conversion_id
            package_conversion_id.sale_id = self.sale_id
        return


class WizApplyPackageConversionLine(models.TransientModel):
    _name = 'wiz.apply.package.conversion.line'
    _description = 'Apply Package Conversion Line'

    wiz_id = fields.Many2one('wiz.apply.package.conversion', string='Wizard', ondelete='cascade')
    package_conversion_id = fields.Many2one('package.conversion', string='Package Conversion')
    package_conversion = fields.Integer(related='package_conversion_id.id', string='Package Conversion ID')
    to_use_with = fields.Selection(related='package_conversion_id.to_use_with', string='To Use With')
    amount = fields.Float(related='package_conversion_id.amount', string='Amount')
    top_up = fields.Boolean(related='package_conversion_id.top_up', string='is Top Up')
    selected = fields.Boolean('Select')

    def button_select(self):
        self.ensure_one()
        self.selected = not self.selected

        action = {
            'type': 'ir.actions.act_window',
            'name': 'Select Package Conversion',
            'view_mode': 'form',
            'res_model': 'wiz.apply.package.conversion',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': self.wiz_id.id
        }
        return action

