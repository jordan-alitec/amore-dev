from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizConvertCorporateSale(models.TransientModel):
    _name = 'wiz.convert.corporate.sale'
    _description = 'Convert Corporate Sale'


    corp_sale_id    = fields.Many2one('corporate.sale', string='Corporate Sale')
    product_id      = fields.Many2one('product.product', string='Product', domain=[('am_type', 'in', ['credit', 'service'])])
    partner_id      = fields.Many2one('res.partner', string='Customer')

    def action_update_corporate_sale(self):
        vals = {
            'state': 'converted',
            'partner_id': self.partner_id.id,
            'product_id': self.product_id.id
        }
        self.corp_sale_id.write(vals)
        return
