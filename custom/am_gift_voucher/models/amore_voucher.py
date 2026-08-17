from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class AmoreVoucher(models.Model):
    _name = 'amore.voucher'
    _description = 'Voucher (Gift)'

    name = fields.Char('Description', required=True)
    origin_credit_package_id = fields.Many2one('credit.package', 'Origin Credit Package', ondelete='restrict')
    origin_service_package_id = fields.Many2one('service.package', 'Origin Service Package', ondelete='restrict')
    amount = fields.Float('Value (S$)')
    discount = fields.Float('Discount')

    origin_partner_id = fields.Many2one('res.partner', 'Origin Member')
    expiry_date = fields.Date('Expiry Date')
    state = fields.Selection([('valid', 'Valid'),
                              ('used', 'Used'),
                              ('expired', 'Expired')], string='Status', default='valid')

    partner_id = fields.Many2one('res.partner', 'Used by')
    usage_date = fields.Date('Usage Date')
