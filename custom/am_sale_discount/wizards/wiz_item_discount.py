from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging
import json

_logger = logging.getLogger(__name__)


class WizItemDiscountSelect(models.TransientModel):
    _name = 'wiz.item.discount.select'
    _description = 'Select the sale order line for the discount'

    sale_id = fields.Many2one('sale.order', 'Sales Order', required=True)
    line_ids = fields.One2many('wiz.item.discount.select.line', 'wiz_id', 'List of Sale Order Line')


class WizItemDiscountSelectLine(models.TransientModel):
    _name = 'wiz.item.discount.select.line'
    _description = 'Line items for wiz.item.discount.select'

    wiz_id = fields.Many2one('wiz.item.discount.select', 'Wizard', ondelete='cascade')
    sale_line_id = fields.Many2one('sale.order.line', 'Sale Order Line')
    product_id = fields.Many2one(related='sale_line_id.product_id', string='Product', readonly=True)
    product_uom_qty = fields.Float(related='sale_line_id.product_uom_qty', string='Quantity', readonly=True)
    data = fields.Char('Data',
                       help='technical field. Holds a json object with the applicable rule ids')

    def button_select(self):
        self.ensure_one()

        # Initialise with the first rule
        rule = json.loads(self.data)[0]
        rule_id = self.env['sale.line.discount.rule'].browse(rule)
        product_cmd = [(0, 0, {'rule_id': rule_id.id,
                               'free_product_id': product.id}) for product in rule_id.product_ids]
        service_cmd = [(0, 0, {'rule_id': rule_id.id,
                               'free_service_id': service.id}) for service in rule_id.service_ids]

        # Create the wizard
        vals = {
            'sale_id': self.wiz_id.sale_id.id,
            'sale_line_id': self.sale_line_id.id,
            'rule_lst': self.data,
            'rule_id': rule,
            'discount_percent': rule_id.discount_percent,
            'discount_amount': rule_id.discount_amount,
            'discount_type': rule_id.discount_percent > 0 and 'percent' or 'cash',
            'free_product_line_ids': product_cmd,
            'free_service_line_ids': service_cmd,
        }
        wiz_id = self.env['wiz.item.discount'].create(vals)

        # Open the wizard
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Select the reward(s)',
            'view_mode': 'form',
            'res_model': 'wiz.item.discount',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id,
        }
        return action


class WizItemDiscount(models.TransientModel):
    _name = 'wiz.item.discount'
    _description = 'Wiz Selection of item discount'

    sale_id = fields.Many2one('sale.order', 'Sales Order', required=True)
    sale_line_id = fields.Many2one('sale.order.line', 'Sale Order Line')
    rule_id = fields.Many2one('sale.line.discount.rule', 'Rule')
    rule_lst = fields.Char('Rule List')
    rule_domain = fields.Binary('Rule Domain', compute='_compute_rule_domain')

    free_product_line_ids = fields.One2many('wiz.item.discount.product', 'wiz_id', 'List of free product')
    free_service_line_ids = fields.One2many('wiz.item.discount.service', 'wiz_id', 'List of free service')
    discount_type = fields.Selection([('cash', 'Cash'),
                                      ('percent', 'Percent')], string='Discount Type', default='percent')

    discount_amount = fields.Float('Discount Amount')
    discount_percent = fields.Float('Discount Percent')
    discount_percent_amount = fields.Float('Discounted Amount', compute='_compute_discount_percent_amount')

    max_reward_product = fields.Integer(related='rule_id.max_reward_product', string='Max Reward Product', readonly=True)
    max_reward_service = fields.Integer(related='rule_id.max_reward_service', string='Max Reward Service', readonly=True)
    max_reward = fields.Integer(related='rule_id.max_reward', string='Max Reward', readonly=True)

    reward_product_count = fields.Integer('Reward Product Count', compute='_compute_reward_count')
    reward_service_count = fields.Integer('Reward Service Count', compute='_compute_reward_count')
    reward_total_count = fields.Integer('Reward Total Count', compute='_compute_reward_count')
    free_product_line_count = fields.Integer('Free Product Count', compute='_compute_reward_count')
    free_service_line_count = fields.Integer('Free Service Count', compute='_compute_reward_count')

    reward_selection_valid = fields.Boolean('Reward Selection Valid', compute='_compute_reward_count')

    rule_count = fields.Integer('Number of Rules', compute='_compute_rule_count')

    is_voucher = fields.Boolean(related='rule_id.is_voucher', string='Is Voucher', readonly=True)
    voucher_number = fields.Char('Voucher Number')

    def _compute_rule_domain(self):
        for rec in self:
            lst = json.loads(rec.rule_lst)
            rec.rule_domain = [('id', 'in', lst)]

    @api.depends('rule_lst')
    def _compute_rule_count(self):
        for rec in self:
            rec.rule_count = len(json.loads(rec.rule_lst)) if rec.rule_lst else 0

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

    @api.depends('discount_percent', 'discount_amount', 'discount_type')
    def _compute_discount_percent_amount(self):
        for rec in self:
            if rec.discount_type == 'percent':
                rec.discount_percent_amount = rec.sale_line_id.price_subtotal * rec.discount_percent / 100
            else:
                rec.discount_percent_amount = rec.discount_amount

    @api.onchange('rule_id')
    def onchange_rule_id(self):
        self.ensure_one()
        self._reset_reward()
        if not self.rule_id:
            return

        self.discount_percent = self.rule_id.discount_percent
        self.discount_amount = self.rule_id.discount_amount
        self.discount_type = 'cash'
        self._update_reward()

    def _reset_reward(self):
        cmd = [(5, 0, 0)]
        self.write({'free_product_line_ids': cmd,
                    'free_service_line_ids': cmd})

    def _update_reward(self):
        """
        Update the reward lines after a change of the selected rule
        """
        product_cmd = [(0, 0, {
            'rule_id': self.rule_id.id,
            'free_product_id': product.id}) for product in self.rule_id.product_ids]

        service_cmd = [(0, 0, {
            'rule_id': self.rule_id.id,
            'free_service_id': service.id}) for service in self.rule_id.service_ids]

        self.write({'free_product_line_ids': product_cmd,
                    'free_service_line_ids': service_cmd})

    def button_select(self):
        # Add the selected discount to the sale order
        self.ensure_one()

        # re-sequence the order lines
        order_line_ids = self.sale_id.order_line.sorted()
        ct = 10
        for line in order_line_ids:
            line.sequence = ct
            ct += 10

        # get the sequence of the selected line
        seq = self.sale_line_id.sequence + 1

        # Add the discount
        cmd = []
        discount_cmd = self._add_discount()
        if discount_cmd:
            discount_cmd[2]['sequence'] = seq
            seq += 1
            cmd.append(discount_cmd)

        # Add the reward products / service
        for line in self.free_product_line_ids.filtered(lambda r: r.selected):
            vals = {
                'sequence': seq,
                'product_id': line.free_product_id.id,
                'name': f"{self.rule_id.name}\nFree Item: {line.free_product_id.name}",
                'product_uom_qty': line.qty,
                'price_unit': 0,
                'am_line_type': 'item_discount',
                'sale_line_origin_id': self.sale_line_id.id
            }
            seq += 1
            cmd.append((0, 0, vals))

        for line in self.free_service_line_ids.filtered(lambda r: r.selected):
            vals = {
                'sequence': seq,
                'product_id': line.free_service_id.id,
                'name': f"{self.rule_id.name}\nFree Service: {line.free_service_id.name}",
                'product_uom_qty': line.qty,
                'price_unit': 0,
                'am_line_type': 'item_discount',
                'sale_line_origin_id': self.sale_line_id.id
            }
            seq += 1
            cmd.append((0, 0, vals))
        self.sale_id.write({'order_line': cmd})
        return

    def _add_discount(self):
        self.ensure_one()
        if self.is_voucher and not self.voucher_number:
            raise UserError('Please enter a voucher number')

        discount_product_id = self._get_discount_product()

        price_unit = self.discount_type == 'percent' and (-self.discount_percent_amount) or (-self.discount_amount)
        if self.discount_type == 'percent':
            name = f'{self.rule_id.name}\nLess Item Discount: {int(self.discount_percent)}%'
        else:
            name = f'{self.rule_id.name}\nLess Item Discount ${self.discount_amount:.2f}'
        if self.is_voucher:
            name += f' (Voucher: {self.voucher_number})'
        if price_unit != 0.0:
            vals = {
                'product_id': discount_product_id.id,
                'name': name,
                'product_uom_qty': 1,
                'price_unit': price_unit,
                'line_locked': True,
                'am_line_type': 'item_discount',
                'item_discount_categ': self.sale_line_id.product_id.get_amore_categ(),
                # We need to populate this field for the computation of the category discount
                'sale_line_origin_id': self.sale_line_id.id,
                'am_reference': self.voucher_number or False,
            }
            return (0, 0, vals)
        return False

    @api.model
    def _get_discount_product(self):
        return self.env['sale.order.line']._get_discount_product()


class WizItemDiscountProduct(models.TransientModel):
    _name = 'wiz.item.discount.product'
    _description = 'Wiz Selection of free products'

    wiz_id = fields.Many2one('wiz.item.discount', 'Wizard', ondelete='cascade')
    name = fields.Char('Name')

    rule_id = fields.Many2one('sale.line.discount.rule', 'Discount Rule')

    free_product_id = fields.Many2one('product.product', 'Free Product')
    qty = fields.Integer('Quantity', default=1)
    selected =  fields.Boolean('Selected')


class WizItemDiscountService(models.TransientModel):
    _name = 'wiz.item.discount.service'
    _description = 'Wiz Selection of free services'

    wiz_id = fields.Many2one('wiz.item.discount', 'Wizard', ondelete='cascade')
    name = fields.Char('Name')

    rule_id = fields.Many2one('sale.line.discount.rule', 'Discount Rule')

    free_service_id = fields.Many2one('product.product', 'Free Service')
    qty = fields.Integer('Quantity', default=1)
    selected = fields.Boolean('Selected')


