from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import json
import logging

_logger = logging.getLogger(__name__)


class WizCategoryDiscount(models.TransientModel):
    _name = 'wiz.category.discount'
    _description = 'Wiz Category Discount'

    sale_id = fields.Many2one('sale.order', 'Sales Order', required=True)
    rule_id = fields.Many2one('sale.category.discount.rule', 'Category Discount')
    rule_domain = fields.Binary('Rule Domain', compute='_compute_rule_domain')
    rule_json = fields.Char('Rule JSON')

    category_amount_json = fields.Char('Category Amount JSON')
    category_amount = fields.Float('Purchased Amount', compute='_compute_category_amount')
    discount_percent = fields.Float('Discount (%)', readonly=True)
    cash_discount = fields.Float('Cash (S$)', readonly=True)
    discount_percent_amount = fields.Float('Discount (S$)', compute='_compute_discount_percent_amount')
    discount_type = fields.Selection([('cash', 'Cash'),
                                      ('percent', 'Percent')], string='Discount Type', default='percent')

    free_product_line_ids = fields.One2many('wiz.category.discount.product', 'wiz_id', 'List of free products')
    free_service_line_ids = fields.One2many('wiz.category.discount.service', 'wiz_id', 'List of Free Services')
    free_product_line_count = fields.Integer('Free Product Count', compute='_compute_reward_count')
    free_service_line_count = fields.Integer('Free Service Count', compute='_compute_reward_count')

    max_reward_product = fields.Integer(related='rule_id.max_reward_product', string='Max Reward Product',
                                        readonly=True)
    max_reward_service = fields.Integer(related='rule_id.max_reward_service', string='Max Reward Service',
                                        readonly=True)
    max_reward = fields.Integer(related='rule_id.max_reward', string='Max Reward', readonly=True)

    reward_product_count = fields.Integer('Reward Product Count', compute='_compute_reward_count')
    reward_service_count = fields.Integer('Reward Service Count', compute='_compute_reward_count')
    reward_total_count = fields.Integer('Reward Total Count', compute='_compute_reward_count')

    reward_selection_valid = fields.Boolean('Reward Selection Valid', compute='_compute_reward_count')

    @api.depends('free_product_line_ids.selected', 'free_service_line_ids.selected')
    def _compute_reward_count(self):
        for rec in self:

            rec.free_product_line_count = len(rec.free_product_line_ids)
            rec.free_service_line_count = len(rec.free_service_line_ids)

            reward_product_ids = rec.free_product_line_ids.filtered(lambda r: r.selected)
            reward_service_ids = rec.free_service_line_ids.filtered(lambda r: r.selected)
            rec.reward_product_count = len(reward_product_ids) > 0 and sum(reward_product_ids.mapped('qty')) or 0
            rec.reward_service_count = len(reward_service_ids) > 0 and sum(reward_service_ids.mapped('qty')) or 0
            rec.reward_total_count = rec.reward_product_count + rec.reward_service_count

            if rec.reward_product_count > rec.max_reward_product or rec.reward_service_count > rec.max_reward_service:
                rec.reward_selection_valid = False
            elif rec.reward_total_count > rec.max_reward:
                rec.reward_selection_valid = False
            else:
                rec.reward_selection_valid = True

    def _compute_rule_domain(self):
        for rec in self:
            lst = json.loads(rec.rule_json)
            rec.rule_domain = [('id', 'in', lst)]

    @api.depends('rule_id')
    def _compute_category_amount(self):
        for rec in self:
            amount_dct = json.loads(self.category_amount_json)
            categ = rec.rule_id.type
            rec.category_amount = amount_dct.get(categ, 0)

    @api.onchange('rule_id')
    def _update_reward_lines(self):

        if not self.rule_id:
            cmd = [(5, 0, 0)]
            self.free_service_line_ids = cmd
            self.free_product_line_ids = cmd
            self.cash_discount = self.discount_percent = 0
            return

        prd_cmd = [(5, 0, 0)]
        added_prd = [(0, 0, {'product_id': prd.id,
                             'name': prd.name}) for prd in self.rule_id.product_ids]
        if added_prd:
            prd_cmd.extend(added_prd)

        service_cmd = [(5, 0, 0)]
        added_service = [(0, 0, {'product_id': service.id,
                                 'name': service.name}) for service in self.rule_id.service_ids]
        if added_service:
            service_cmd.extend(added_service)

        if self.rule_id.discount_percent > 0:
            self.discount_type = 'percent'
        else:
            self.discount_type = 'cash'

        self.free_product_line_ids = prd_cmd
        self.free_service_line_ids = service_cmd
        self.cash_discount = self.rule_id.discount_amount
        self.discount_percent = self.rule_id.discount_percent

    @api.depends('discount_percent', 'cash_discount', 'discount_type')
    def _compute_discount_percent_amount(self):
        for rec in self:
            if rec.discount_type == 'percent':
                rec.discount_percent_amount = rec.category_amount * rec.discount_percent / 100
            else:
                rec.discount_percent_amount = rec.cash_discount

    @api.model
    def _get_discount_product(self):
        return self.env['sale.order.line']._get_discount_product()

    def redeem_reward(self):
        self.ensure_one()
        cmd = []

        # add a section for category discount
        sequence = self.sale_id._get_next_seq()
        cmd.append((0, 0, {
            'sequence': sequence,
            'display_type': 'line_section',
            'name': 'Category Discount'
        }))

        discount_line = self._add_discount()
        if discount_line:
            cmd.append(discount_line)

        # Product
        for line in self.free_product_line_ids.filtered(lambda r: r.selected):
            sequence = self.sale_id._get_next_seq()
            vals = {
                'sequence': sequence,
                'categ_discount_type': self.rule_id.type,
                'am_line_type': 'category_discount',
                'product_id': line.product_id.id,
                'name': '%s \nFree Product (Category)' % line.product_id.name,
                'price_unit': 0,
                'product_uom_qty': line.qty,
                'line_locked': True,
            }
            cmd.append((0, 0, vals))

        # Service
        for line in self.free_service_line_ids.filtered(lambda r: r.selected):
            sequence = self.sale_id._get_next_seq()
            vals = {
                'sequence': sequence,
                'categ_discount_type': self.rule_id.type,
                'am_line_type': 'category_discount',
                'product_id': line.product_id.id,
                'name': '%s \nFree Service (Category)' % line.product_id.name,
                'price_unit': 0,
                'product_uom_qty': line.qty,
                'line_locked': True,
            }
            cmd.append((0, 0, vals))

        if cmd:
            self.sale_id.write({'order_line': cmd})
        return

    def _add_discount(self):
        self.ensure_one()
        discount_product_id = self._get_discount_product()

        # Compute discount directly from rule_id and category_amount_json to avoid
        # stale wizard field values when the rule is changed via onchange in the dialog.
        rule = self.rule_id
        amount_dct = json.loads(self.category_amount_json or '{}')
        category_amount = amount_dct.get(rule.type, 0)

        if rule.discount_percent:
            discount_amount = category_amount * rule.discount_percent / 100
            name = f'{rule.name}\nLess Category Discount\nGross: ${category_amount:.2f}'
        elif rule.discount_amount:
            discount_amount = rule.discount_amount
            name = f'{rule.name}\nLess Category Discount'
        else:
            return False

        price_unit = -discount_amount
        if price_unit != 0.0:
            sequence = self.sale_id._get_next_seq()
            vals = {
                'sequence': sequence,
                'categ_discount_type': rule.type,
                'am_line_type': 'category_discount',
                'product_id': discount_product_id.id,
                'name': name,
                'price_unit': price_unit,
                'product_uom_qty': 1,
                'line_locked': True,
            }
            return (0, 0, vals)
        return False


class WizCategoryDiscountProduct(models.TransientModel):
    _name = 'wiz.category.discount.product'
    _description = 'wiz category discount free product'

    wiz_id = fields.Many2one('wiz.category.discount', 'Wizard', ondelete='cascade')
    name = fields.Char('Name')

    product_id = fields.Many2one('product.product', 'Free Product')
    qty = fields.Integer('Quantity', default=1)
    selected = fields.Boolean('Selected')


class WizCategoryDiscountService(models.TransientModel):
    _name = 'wiz.category.discount.service'
    _description = 'List of free service for category discount'

    wiz_id = fields.Many2one('wiz.category.discount', string='Wizard', ondelete='cascade')
    product_id = fields.Many2one('product.product', string='Product')
    qty = fields.Integer('Quantity', default=1)
    name = fields.Char('Name')
    selected = fields.Boolean('Selected')


