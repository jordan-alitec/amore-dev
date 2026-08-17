from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class DiscountRule(models.AbstractModel):
    _name = 'discount.rule'
    _description = 'Discount Rule'

    name = fields.Char('Name')

    # Requirements
    min_amount = fields.Float('Min Amount (S$)')

    # Constraints
    start_date = fields.Date('Start date')
    end_date = fields.Date('End date')
    active = fields.Boolean('Active', default=True)


class SaleOrderDiscountRule(models.Model):
    _name = 'sale.order.discount.rule'
    _description = 'Sale Order Discount Rule'
    _inherit = 'discount.rule'

    order_discount_type = fields.Selection([('normal', 'Normal'), ('voucher', 'Voucher')],
                                           string='Type', default='normal', required=True)

    # Rewards
    discount_amount = fields.Float('Discount Amount')

    max_reward_product = fields.Integer('Max Reward Product')
    max_reward_service = fields.Integer('Max Reward Service')
    max_reward = fields.Integer('Max Reward')

    product_ids = fields.Many2many('product.product', 'order_discount_reward_product', 'rule_id', 'product_id', string='Free Product',
                                   domain=[('detailed_type', 'in', ['product', 'consu'])])
    service_ids = fields.Many2many('product.product', 'order_discount_reward_service', 'rule_id', 'product_id', string='Free Service',
                                   domain=[('detailed_type', 'in', ['service'])])


class SaleLineDiscountRule(models.Model):
    _name = 'sale.line.discount.rule'
    _description = 'Sale Line Discount Rule'
    _inherit = 'discount.rule'

    # Additional Requirements
    is_brand_rule = fields.Boolean('Is Brand Rule', default=False)
    product_id = fields.Many2one(
        'product.product', 'Applied to',
        domain=lambda recs: ['|', ('end_date', '=', False), ('end_date', '>=', fields.Date.context_today(recs))],
    )
    brand_id = fields.Many2one('product.brand', 'Brand Applied to')
    min_qty = fields.Integer('Min Qty')
    min_amount = fields.Float('Min Amount')

    is_voucher = fields.Boolean('Is Voucher', default=False)

    # Rewards
    discount_percent = fields.Float('Discount Percent')
    discount_amount = fields.Float('Cash Discount')

    max_reward_product = fields.Integer('Max Reward Product')
    max_reward_service = fields.Integer('Max Reward Service')
    max_reward = fields.Integer('Max Reward')

    product_ids = fields.Many2many('product.product', 'item_discount_reward_product', 'rule_id', 'product_id', string='Free Product',
                                   domain=[('detailed_type', 'in', ['product', 'consu'])])
    service_ids = fields.Many2many('product.product', 'item_discount_reward_service', 'rule_id', 'product_id', string='Free Service',
                                   domain=[('detailed_type', 'in', ['service'])])



class SaleCategoryDiscountRule(models.Model):
    _name = 'sale.category.discount.rule'
    _description = 'Sale Category Discount Rule'
    _inherit = 'discount.rule'

    # Additional Requirements
    type = fields.Selection([
        ('wellness', 'Wellness Service'),
        ('fitness', 'Fitness Service'),
        ('pt', 'PT Service'),
        ('product', 'Product')], string="Type")

    # Rewards
    discount_percent = fields.Float('Discount Percent')
    discount_amount = fields.Float('Discount Amount')

    max_reward_product = fields.Integer('Max Reward Product')
    max_reward_service = fields.Integer('Max Reward Service')
    max_reward = fields.Integer('Max Reward')

    product_ids = fields.Many2many('product.product', 'category_discount_reward_product', 'rule_id', 'product_id', string='Free Product',
                                   domain=[('detailed_type', 'in', ['product', 'consu'])])
    service_ids = fields.Many2many('product.product', 'category_discount_reward_service', 'rule_id', 'product_id', string='Free Service',
                                      domain=[('detailed_type', 'in', ['service'])])


