from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)

ANNIVERSARY_DISCOUNT = 0.5


class ProductActivity(models.Model):
    _inherit = 'product.activity'

    benefit_category_id = fields.Many2one('year.benefit.category', string='Anniversary Category Discount', ondelete='restrict')

    def get_anniversary_price(self):
        self.ensure_one()
        if not self.birthday_discount_disallowed:
            return self.default_price * ANNIVERSARY_DISCOUNT
        else:
            return self.default_price