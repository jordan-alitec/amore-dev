from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import json
import logging

_logger = logging.getLogger(__name__)


class WizardOrderDiscount(models.TransientModel):
    _name = 'wiz.order.discount'
    _description = 'Wiz Order Discount'

    sale_id = fields.Many2one('sale.order', 'Sales Order', required=True)
    rule_id = fields.Many2one('sale.order.discount.rule', 'Order Discount')
    rule_domain = fields.Binary('Rule Domain', compute='_compute_rule_domain')
    rule_json = fields.Char('Rule JSON')

    order_discount_type = fields.Selection(related='rule_id.order_discount_type', string='Type')
    voucher_number = fields.Char('Voucher Number')

    discount_amount = fields.Float(related='rule_id.discount_amount', string='Discount (S$)')
    free_service_line_ids = fields.One2many('wiz.order.discount.service', 'wiz_id', 'List of free services')
    free_product_line_ids = fields.One2many('wiz.order.discount.product', 'wiz_id', 'List of free products')
    free_product_line_count = fields.Integer('Free Product Count', compute='_compute_reward_count')
    free_service_line_count = fields.Integer('Free Service Count', compute='_compute_reward_count')

    max_reward_product = fields.Integer(related='rule_id.max_reward_product', string='Max Reward Product', readonly=True)
    max_reward_service = fields.Integer(related='rule_id.max_reward_service', string='Max Reward Service', readonly=True)
    max_reward = fields.Integer(related='rule_id.max_reward', string='Max Reward', readonly=True)

    reward_product_count = fields.Integer('Reward Product Count', compute='_compute_reward_count')
    reward_service_count = fields.Integer('Reward Service Count', compute='_compute_reward_count')
    reward_total_count = fields.Integer('Reward Total Count', compute='_compute_reward_count')

    reward_selection_valid = fields.Boolean('Reward Selection Valid', compute='_compute_reward_count')

    def _compute_rule_domain(self):
        for rec in self:
            lst = json.loads(rec.rule_json) if rec.rule_json else []
            rec.rule_domain = [('id', 'in', lst)]
        return

    @api.depends('rule_id', 'free_product_line_ids.selected', 'free_service_line_ids.selected')
    def _compute_reward_count(self):
        for rec in self:

            rec.free_product_line_count = len(rec.free_product_line_ids)
            rec.free_service_line_count = len(rec.free_service_line_ids)

            reward_product_ids = rec.free_product_line_ids.filtered(lambda r: r.selected)
            reward_service_ids = rec.free_service_line_ids.filtered(lambda r: r.selected)
            rec.reward_product_count = len(reward_product_ids) > 0 and sum(reward_product_ids.mapped('qty')) or 0
            rec.reward_service_count = len(reward_service_ids) > 0 and sum(reward_service_ids.mapped('qty')) or 0
            rec.reward_total_count = rec.reward_product_count + rec.reward_service_count
            if not rec.rule_id:
                rec.reward_selection_valid = False
            elif rec.reward_product_count > rec.max_reward_product or rec.reward_service_count > rec.max_reward_service:
                rec.reward_selection_valid = False
            elif rec.reward_total_count > rec.max_reward:
                rec.reward_selection_valid = False
            else:
                rec.reward_selection_valid = True


    @api.onchange('rule_id')
    def onchange_rule_id(self):
        self.ensure_one()
        self._reset_reward()
        if not self.rule_id:
            return

        self.discount_amount = self.rule_id.discount_amount
        self._update_reward()

    def _reset_reward(self):
        cmd = [(5, 0, 0)]
        self.write({'free_product_line_ids': cmd,
                    'free_service_line_ids': cmd})

    def _update_reward(self):
        """
        Update the reward lines after a change of the selected rule
        """
        product_cmd = [(0, 0, {'product_id': product.id,
                               'name': product.name}) for product in self.rule_id.product_ids]
        service_cmd = [(0, 0, {'product_id': service.id,
                               'name': service.name}) for service in self.rule_id.service_ids]

        self.write({'free_product_line_ids': product_cmd,
                    'free_service_line_ids': service_cmd})

    def redeem_reward(self):
        self.ensure_one()
        cmd = []

        # Add a section
        sequence = self.sale_id._get_next_seq()
        cmd.append((0, 0, {
            'sequence': sequence,
            'name': 'Order Discount',
            'display_type': 'line_section',
        }))

        if self.discount_amount != 0:
            discount_product_id = self._get_discount_product()
            sequence = self.sale_id._get_next_seq()
            if self.order_discount_type == 'voucher':
                if not self.voucher_number:
                    raise UserError('Please enter a voucher number')
                line_name = f'Less Order Discount (Voucher: {self.voucher_number})'
            else:
                line_name = 'Less Order Discount'
            vals = {
                'sequence': sequence,
                'product_id': discount_product_id.id,
                'name': line_name,
                'product_uom_qty': 1,
                'price_unit': -self.discount_amount,
                'am_line_type': 'order_discount',
                'am_reference': self.voucher_number or False,
            }
            cmd.append((0, 0, vals))

        # Add free product / Service
        for line in self.free_product_line_ids.filtered(lambda r: r.selected):
            sequence = self.sale_id._get_next_seq()
            vals = {
                'sequence': sequence,
                'product_id': line.product_id.id,
                'name': f"Free Item: {line.product_id.name}",
                'product_uom_qty': line.qty,
                'price_unit': 0,
                'am_line_type': 'order_discount'
            }
            cmd.append((0, 0, vals))

        for line in self.free_service_line_ids.filtered(lambda r: r.selected):
            sequence = self.sale_id._get_next_seq()
            vals = {
                'sequence': sequence,
                'product_id': line.product_id.id,
                'name': f"Free Item: {line.product_id.name}",
                'product_uom_qty': line.qty,
                'price_unit': 0,
                'am_line_type': 'order_discount'
            }
            cmd.append((0, 0, vals))

        if cmd:
            self.sale_id.write({'order_line': cmd})
        return

    @api.model
    def _get_discount_product(self):
        return self.env['sale.order.line']._get_discount_product()



class WizardOrderDiscountProduct(models.TransientModel):
    _name = 'wiz.order.discount.product'
    _description = 'Wiz Order Discount Free Product'

    wiz_id = fields.Many2one('wiz.order.discount', 'Wizard', ondelete='cascade')
    name = fields.Char('Name')
    product_id = fields.Many2one('product.product', 'Free Product')
    qty = fields.Integer('Quantity', default=1)
    selected = fields.Boolean('Selected')


class WizardOrderDiscountService(models.TransientModel):
    _name = 'wiz.order.discount.service'
    _description = 'Wiz Order Discount Free Service'

    wiz_id = fields.Many2one('wiz.order.discount', 'Wizard', ondelete='cascade')
    name = fields.Char('Name')
    product_id = fields.Many2one('product.product', 'Free Service')
    qty = fields.Integer('Quantity', default=1)
    selected = fields.Boolean('Selected')
