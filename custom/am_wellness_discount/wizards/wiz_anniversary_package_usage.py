from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizAnniversaryPackageUsage(models.TransientModel):
    _name = 'wiz.anniversary.package.usage'
    _description = 'Wizard to summarise the usage of the anniversary package'

    credit_package_id = fields.Many2one('credit.package', 'Credit Package')


class WizAnniversaryPackageUsageLine(models.TransientModel):
    _name = 'wiz.anniversary.package.usage.line'
    _description = 'Wizard line to summarise the usage of the anniversary package'

    wiz_id = fields.Many2one('wiz.anniversary.package.usage', 'Wizard', ondelete='cascade')
    product_activity_id = fields.Many2one('product.activity', 'Product Activity')
    anniversary_discount_categ_id = fields.Many2one('year.benefit.category', 'Anniversary Discount Category')
    usage_date = fields.Date('Usage Date')