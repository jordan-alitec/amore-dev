from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)

# CommissionConfig Model
# In this table, we will store values with hardcoded code names.
# The code names are used in different places in the code to retrieve the commission percentage based on the amount.

# Therapist:
# - am_sale_commission.range_sale_referral_spa_01: 0.5% for amount [0 and 19,999]
# - am_sale_commission.range_sale_referral_spa_02: 0.65 for amount [20,000 and 29,999]
# - am_sale_commission.range_sale_referral_spa_03: 0.8 for amount [30,000 and 100,000]
# - am_sale_commission.base_product_commission: 7%
# - am_sale_commission.additional_product_commission: 3%



class CommissionConfig(models.Model):
    _name = 'commission.config'
    _description = 'Commission Configuration'

    name = fields.Char('Name', default='Code')
    range_minimum = fields.Float('Range Minimum')
    range_maximum = fields.Float('Range Maximum')
    value_percent = fields.Float('Value (%)')


    @api.model
    def get_therapist_commission_from_range(self, amount):
        """
        Get the commission percentage based on the given amount.
        :param amount: float, the amount to check against the ranges
        :return: float, the commission percentage
        """
        if not amount:
            return 0.0

        code_lst = ['am_sale_commission.range_sale_referral_spa_01',
                    'am_sale_commission.range_sale_referral_spa_02',
                    'am_sale_commission.range_sale_referral_spa_03']

        commission = self.search([
            ('range_minimum', '<=', amount),
            ('range_maximum', '>=', amount),
            ('name', 'in', code_lst)
        ], limit=1)

        if commission:
            return commission.value_percent

        return 0.0