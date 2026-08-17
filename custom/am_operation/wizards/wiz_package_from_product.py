from odoo import api, fields, models, _
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizardPackageFromProduct(models.TransientModel):
    _name = 'wiz.package.from.product'
    _description = 'Wiz Create Package from Product'
    _rec_name = 'product_id'

    product_id = fields.Many2one('product.template', 'Product')
    partner_id = fields.Many2one('res.partner', 'Customer')
    note = fields.Text('Note')

    def action_create(self):
        return self.product_id._create_package(self.partner_id, note=self.note)

