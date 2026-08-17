from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizPackageSummary(models.TransientModel):
    _name = 'wiz.package.summary'
    _description = 'Package Summary (after Conversion)'

    src_credit_package_id = fields.Many2one('credit.package', 'Source Credit Package')
    src_service_package_id = fields.Many2one('service.package', 'Source Service Package')
    dest_credit_package_id = fields.Many2one('credit.package', 'Destination Credit Package')
    dest_service_package_id = fields.Many2one('service.package', 'Destination Service Package')
    name = fields.Char('Name')
    type = fields.Selection([('credit', 'Credit'), ('service', 'Service'), ('combo', 'Combo')], 'Type')
    target = fields.Selection([('src', 'Source'), ('dest', 'Destination')], 'Target')

    product_id = fields.Many2one('product.product', 'Product')
    balance = fields.Float('Balance')
    conversion_amount = fields.Float('Conversion Amount')