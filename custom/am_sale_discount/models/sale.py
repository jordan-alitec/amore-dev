from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import json
import datetime
import logging

_logger = logging.getLogger(__name__)

CATEG = [('wellness', 'Wellness Service'),
        ('fitness', 'Fitness Service'),
        ('pt', 'PT Service'),
        ('product', 'Product')]


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    category_discount_lock = fields.Boolean('Category Discount Lock', compute='_compute_discount_lock')
    order_discount_lock = fields.Boolean('Order Discount Lock', compute='_compute_discount_lock')
    item_discount_lock = fields.Boolean('Item Discount Lock', compute='_compute_discount_lock')

    explain_mode = fields.Boolean('Explain Mode', default=False)

    @api.depends('order_line')
    def _compute_discount_lock(self):
        """
        If there is any category discount in the order_line, no new item discount can be added
        """
        for rec in self:
            rec.order_discount_lock = False
            rec.category_discount_lock = False
            rec.item_discount_lock = False

            order_discount_ids = rec.order_line.filtered(lambda i: i.am_line_type == 'order_discount')
            if len(order_discount_ids) > 0:
                rec.order_discount_lock = True
                rec.category_discount_lock = True
                rec.item_discount_lock = True
                continue

            res = rec._get_applicable_category_discount()
            if len(res) == 0:
                rec.category_discount_lock = True

            discount_used_ids = self._line_item_discount_used()
            ct = 0
            for line in (self.order_line - discount_used_ids):
                rule_ids = line._get_applicable_item_discount()
                ct += len(rule_ids)
            if ct == 0:
                rec.item_discount_lock = True

    def get_applicable_discounts(self):
        """
        Return a dict indicating which discount types can still be applied to this order.
        {
            'order': bool,
            'category': bool,
            'item': bool,
        }
        """
        self.ensure_one()
        has_order_discount = bool(self.order_line.filtered(lambda l: l.am_line_type == 'order_discount'))

        # Order discount
        if has_order_discount:
            order = False
        else:
            domain = [
                ('min_amount', '<=', self.amount_untaxed),
                ('start_date', '<=', fields.Date.today()),
                ('end_date', '>=', fields.Date.today()),
            ]
            order = bool(self.env['sale.order.discount.rule'].search(domain, limit=1))

        # Category discount
        category = (not has_order_discount) and bool(self._get_applicable_category_discount())

        # Item discount
        if has_order_discount:
            item = False
        else:
            discount_used_ids = self._line_item_discount_used()
            item = any(
                line._get_applicable_item_discount()
                for line in (self.order_line - discount_used_ids)
            )

        return {'order': order, 'category': category, 'item': item}

    def action_select_package(self):
        self.ensure_one()
        if self.order_discount_lock:
            raise UserError('You cannot add anything else because there is an order discount')
        return super(SaleOrder, self).action_select_package()

    def _line_item_discount_used(self):
        """
        Return the sale order lines that have been used by a discount item rule
        """
        self.ensure_one()
        return self.order_line.mapped('sale_line_origin_id')

    def button_line_discount(self):
        self.ensure_one()

        no_discount_action = {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': "Warning",
                'message': "No applicable Item Discount",
                'sticky': False,
                }
        }

        discount_used_ids = self._line_item_discount_used()
        res = []
        for line in (self.order_line - discount_used_ids):
            if line.price_subtotal <= 0:
                continue
            rule_ids = line._get_applicable_item_discount()
            if not rule_ids:
                continue

            line_vals = {
                'sale_line_id': line.id,
                'data': json.dumps(rule_ids.ids)
            }
            res.append((0, 0, line_vals))

        if not res:
            return no_discount_action

        vals = {
            'sale_id': self.id,
            'line_ids': res
        }
        wiz_id = self.env['wiz.item.discount.select'].create(vals)

        action = {
            'type': 'ir.actions.act_window',
            'name': 'Item Discount',
            'view_mode': 'form',
            'res_model': 'wiz.item.discount.select',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id
        }
        return action

    def button_order_discount(self):
        self.ensure_one()

        # is there already an order discount line ?
        order_discount_line_id = self.order_line.filtered(lambda r: r.am_line_type == 'order_discount')
        if order_discount_line_id:
            return

        # Get the applicable rules
        domain = [('min_amount', '<=', self.amount_untaxed),
                  ('start_date', '<=', fields.Date.today()),
                  ('end_date', '>=', fields.Date.today())]
        rule_ids = self.env['sale.order.discount.rule'].search(domain)

        if not rule_ids:
            raise UserError('No Applicable Order Discount')

        rule_json = json.dumps(rule_ids.ids)

        # Create a wizard
        vals = {
            'sale_id': self.id,
            'rule_json': rule_json,
        }
        wiz_id = self.env['wiz.order.discount'].create(vals)

        action = {
            'type': 'ir.actions.act_window',
            'name': 'Order Discount',
            'view_mode': 'form',
            'res_model': 'wiz.order.discount',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id
        }
        return action

    def _get_applicable_category_discount(self):
        self.ensure_one()
        amount = dict([])
        amount['wellness'], amount['fitness'], amount['pt'], amount['product'] = self._calculate_amount_category()
        categ_lst = ['wellness', 'fitness', 'pt', 'product']
        today = fields.Date.today()

        existing_categ_discount_lst = self.order_line.mapped('categ_discount_type')

        res = []
        for categ in categ_lst:
            if categ in existing_categ_discount_lst:
                continue

            domain = [
                ('min_amount', '<=', amount[categ]),
                ('start_date', '<=', today),
                ('end_date', '>=', today),
                ('type', '=', categ)
            ]
            rule_ids = self.env['sale.category.discount.rule'].search(domain)
            if rule_ids:
                res.extend(rule_ids.ids)
        return res

    def button_category_discount(self):
        self.ensure_one()

        amount = dict([])
        amount['wellness'], amount['fitness'], amount['pt'], amount['product'] = self._calculate_amount_category()

        res = self._get_applicable_category_discount()
        if not res:
            raise UserError('No Category Discounts can be applied')

        vals = {
            'sale_id': self.id,
            'rule_id': res[0],
            'rule_json': json.dumps(res),
            'category_amount_json': json.dumps(amount)
        }
        wiz_id = self.env['wiz.category.discount'].create(vals)
        wiz_id._update_reward_lines()

        action = {
            'type': 'ir.actions.act_window',
            'name': 'Category Discount',
            'view_mode': 'form',
            'res_model': 'wiz.category.discount',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id
        }
        return action

    def _calculate_amount_category(self):
        """
        calculate the amount per category
        """
        self.ensure_one()
        line_ids = self.order_line
        wellness_total = fitness_total = pt_total = 0

        # Product total
        product_line_ids = line_ids.filtered(lambda r: r.product_id.detailed_type in ['product', 'consu'] or
                                                       r.item_discount_categ == 'product')
        total_lst = product_line_ids.mapped('price_subtotal')
        product_total = total_lst and sum(total_lst) or 0.0

        # wellness service
        product_line_ids = line_ids.filtered(
            lambda r: r.product_id.detailed_type == 'service' and
                      (r.item_discount_categ == 'wellness' or r.product_id.division == 'wellness'))
        total_wellness_lst = product_line_ids.mapped('price_subtotal')
        wellness_total = total_wellness_lst and sum(total_wellness_lst) or 0.0

        # fitness service
        product_line_ids = line_ids.filtered(
            lambda r: r.product_id.detailed_type == 'service' and
                      (r.item_discount_categ == 'fitness' or r.product_id.division == 'fitness'))
        total_lst = product_line_ids.mapped('price_subtotal')
        fitness_total = total_lst and sum(total_lst) or 0.0

        # pt service
        product_line_ids = line_ids.filtered(
            lambda r: r.product_id.detailed_type == 'service' and
                      (r.item_discount_categ == 'pt' or r.product_id.division == 'pt'))
        total_lst = product_line_ids.mapped('price_subtotal')
        pt_total = total_lst and sum(total_lst) or 0.0

        return wellness_total, fitness_total, pt_total, product_total

    def button_remove_order_discount(self):
        """
        Remove all the order discount lines as well as the section
        """
        self.ensure_one()
        to_remove_ids = self.order_line.filtered(lambda i: i.am_line_type == 'order_discount')
        to_remove_ids.unlink()
        line_section_ids = self.order_line.filtered(lambda i: i.display_type == 'line_section' and i.name == 'Order Discount')
        line_section_ids.unlink()

    def button_remove_category_discount(self):
        """
        Remove all the category discount lines as well as the section
        """
        self.ensure_one()
        to_remove_ids = self.order_line.filtered(lambda i: i.categ_discount_type)
        to_remove_ids.unlink()
        line_section_ids = self.order_line.filtered(lambda i: i.display_type == 'line_section' and i.name == 'Category Discount')
        line_section_ids.unlink()

    def _spread_discount_to_lines(self, total_without_discount, total_discount):
        """
        Spread the discount to the lines.
        Complete Rewrite of the method defined in am_operation, for a more complex allocation. In this version, we allocate the
        line discount first to the related line item, then we spread the remaining to the other lines.
        """
        self.ensure_one()
        msg = f'Order Total Before Discount = {total_without_discount:,.2f}\n'

        # Compute Total Line Discount
        line_discount_ids = self.order_line.filtered(lambda i: i.sale_line_origin_id and i.price_subtotal < 0)
        total_line_discount_lst = line_discount_ids.mapped('price_subtotal')
        total_line_discount = total_line_discount_lst and sum(total_line_discount_lst) or 0.0
        msg += f'Total of Line Discount(s) = {total_line_discount:,.2f}\n'

        # Compute Total Category Discount
        category_discount_ids = self.order_line.filtered(lambda i: i.categ_discount_type)
        wellness_total, fitness_total, pt_total, product_total = self._calculate_amount_category()
        discount_by_categ = {
            'wellness': {'discount_total': 0, 'sale_total': wellness_total},
            'fitness': {'discount_total': 0, 'sale_total': fitness_total},
            'pt': {'discount_total': 0, 'sale_total': pt_total},
            'product': {'discount_total': 0, 'sale_total': product_total}
        }

        total_category_discount = 0
        for categ in CATEG:
            line_ids = category_discount_ids.filtered(lambda i: i.categ_discount_type == categ[0])
            lst = line_ids.mapped('price_subtotal')
            category_discount_total = lst and sum(lst) or 0.0
            discount_by_categ[categ[0]]['discount_total'] = category_discount_total
            total_category_discount += category_discount_total
            if category_discount_total:
                sale_total = discount_by_categ[categ[0]]['sale_total']
                msg += f'{categ[1]} Discount = {category_discount_total:,.2f} (Category Sales = {sale_total:,.2f})\n'

        # Compute Global Discount
        total_before_global_discount = total_without_discount + total_line_discount + total_category_discount
        msg += f'Order Total Before Order Discount = {total_before_global_discount:,.2f}\n\n'

        global_discount = total_discount - total_line_discount - total_category_discount
        msg += f'Order discount = {global_discount:,.2f}\n'
        msg += f'Total Discount = {total_discount:,.2f}\n'

        allocated_tendered = 0

        for line in self.order_line.filtered(lambda r: r.price_subtotal >= 0 and not r.display_type):
            residual_amount = line.price_subtotal
            line_msg = f'{msg}\n'

            # Apply the line discount
            related_line_discount_id = line_discount_ids.filtered(lambda r: r.sale_line_origin_id == line)
            if related_line_discount_id:
                line_msg += f'Line before Line Discount = {residual_amount:,.2f}\n'
                line_discount = related_line_discount_id.price_subtotal
                line_msg += f'Line Discount = {related_line_discount_id.price_subtotal:,.2f}\n'
                residual_amount += line_discount
                line_msg += f'Line after Line Discount = {residual_amount:,.2f}\n'
            else:
                line_msg += f'Line Before Discount = {residual_amount:,.2f}\n'

            # Apply the category discount
            line_categ = line.product_id.get_amore_categ()
            if not line_categ or line_categ not in discount_by_categ:
                _logger.warning(
                    "Skipping discount distribution for product '%s' (no or invalid category: %s)",
                    line.product_id.display_name, line_categ
                )
                continue
            categ_discount = discount_by_categ[line_categ]['discount_total']
            categ_total = discount_by_categ[line_categ]['sale_total']
            if categ_discount and categ_total:
                line_categ_discount = categ_discount / categ_total * residual_amount
                line_msg += f'Category Discount ({line_categ}) = {line_categ_discount:,.2f} = {categ_discount:,.2f} / {categ_total:,.2f} * {residual_amount:,.2f}\n'
                residual_amount += line_categ_discount
                line_msg += f'Line after Category Discount = {residual_amount:,.2f}\n'

            # Apply the global discount
            if global_discount and total_before_global_discount:
                line_global_discount = global_discount / total_before_global_discount * residual_amount
                line_msg += f'Order Discount = {line_global_discount:,.2f} = {global_discount:,.2f} / {total_before_global_discount:,.2f} * {residual_amount:,.2f}\n'
                residual_amount += line_global_discount

            line.tendered_amount = residual_amount
            line.discount_amount = line.price_subtotal - residual_amount
            allocated_tendered += line.price_subtotal - residual_amount

            line_msg += f'\nDiscount = {line.discount_amount:,.2f}\n'
            line_msg += f'Amount After Discount = {residual_amount:,.2f}\n'

            additional_msg = self._additional_explain_mode_msg()
            if additional_msg:
                line_msg += additional_msg

            line.discount_formula = line_msg

        return allocated_tendered

    def _additional_explain_mode_msg(self):
        """
        Additional message to be added in the explain mode
        In particular: Add the GST amount, and the amount to pay after GST
        Finally, this method can be extended to add more information such as the package conversion amount
        """
        self.ensure_one()
        amount_tax = self.amount_tax
        total = self.amount_total
        msg = f"\n------ Order ------\nBefore GST = {self.amount_untaxed}\nGST = {amount_tax:,.2f}\n"
        msg += f"After GST = {total:,.2f}\n"
        return msg


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    sale_line_origin_id = fields.Many2one('sale.order.line', 'Sale Line Origin', ondelete='restrict')

    order_date = fields.Datetime(related='order_id.date_order', string='Date', store=False)

    item_discount_categ = fields.Selection(CATEG, string='Item Discount Categ',
                                           help='Technical field - category for item discount. '
                                                'It is used when computing the amount eligible for category discount '
                                                'it is set for example in item discount line, so as to allocate the '
                                                'item discount to a category')

    categ_discount_type = fields.Selection(CATEG, string='Category Discount Type',
                                           help='Technical field - it indicates that the line is a category discount')

    am_line_type = fields.Selection(selection_add=[
        ('order_discount', 'Order Discount'),
        ('item_discount', 'Item Discount'),
        ('category_discount', 'Category Discount'),
    ])

    show_remove_discount_button = fields.Boolean(compute='_compute_show_remove_discount_button')
    show_remove_category_discount = fields.Boolean(compute='_compute_show_remove_category_discount')

    # Fields to explain the discount to end-users
    discount_amount = fields.Float('Discount Amount', help='Amore Discount amount for this line',
                                   compute='_calculate_discount_amount')
    am_subtotal = fields.Float('AM Subtotal', compute='_calculate_discount_amount')
    discount_formula = fields.Text('Discount Allocation Formula', help='Discount formula for this line')

    @api.depends('tendered_amount', 'price_subtotal')
    def _calculate_discount_amount(self):
        for rec in self:
            rec.discount_amount = rec.tendered_amount > 0 and -(rec.price_subtotal - rec.tendered_amount) or 0.0
            rec.am_subtotal = rec.tendered_amount > 0 and rec.price_subtotal or 0.0

    def _compute_show_remove_discount_button(self):
        for record in self:
            record.show_remove_discount_button = (
                    record.order_id.state == 'draft' and
                    record.display_type == 'line_section' and
                    record.name == 'Order Discount' and
                    record.order_id.order_discount_lock
            )

    def action_remove_order_discount(self):
        self.ensure_one()
        self.order_id.button_remove_order_discount()

    def _compute_show_remove_category_discount(self):
        for record in self:
            record.show_remove_category_discount = (
                    record.order_id.state == 'draft' and
                    record.display_type == 'line_section' and
                    record.name == 'Category Discount' and
                    record.order_id.category_discount_lock and
                    not record.order_id.order_discount_lock
            )

    def action_remove_category_discount(self):
        self.ensure_one()
        self.order_id.button_remove_category_discount()

    def unlink(self):
        """
        Prevent deleting a line if it is linked to a category discount
        """
        # If there is an order discount, only the order discount line can be deleted
        for rec in self.filtered(lambda r: r.product_uom_qty > 0):
            if rec.order_id.order_discount_lock and rec.am_line_type != 'order_discount':
                msg = "You cannot delete this sale order line because there is an order discount line"
                raise UserError(msg)

        # Prevent delete a line if there is a category discount
        for rec in self.filtered(lambda r: r.price_unit * r.product_uom_qty  > 0):
            if rec.line_categ_lock():
                msg = 'You cannot delete the product %s because it is linked to a category discount' % rec.product_id.name
                raise UserError(msg)

        super(SaleOrderLine, self).unlink()

    def button_qty_add(self):
        """
        Do not modify if there is a categ lock or an item discount lock
        """
        self.ensure_one()
        if self.line_categ_lock() or self.line_item_lock() or self.order_id.order_discount_lock:
            return
        super(SaleOrderLine, self).button_qty_add()

    def button_qty_deduct(self):
        """
        Do not modify if there is a categ lock or an item discount lock
        """
        self.ensure_one()
        if self.line_categ_lock() or self.line_item_lock() or self.order_id.order_discount_lock:
            return
        return super(SaleOrderLine, self).button_qty_deduct()

    def line_categ_lock(self):
        """
        Return true if there is a discount line in the sale order for the category (amore_categ) of the product
        """
        self.ensure_one()
        if not self.product_id:
            return False

        line_categ = self.product_id.get_amore_categ()
        if not line_categ:
            return False

        discount_categ_line_id = self.order_id.order_line.filtered(lambda r: r.categ_discount_type == line_categ)
        if discount_categ_line_id:
            return True

        return False

    def line_item_lock(self):
        """
        return true if there is a related item discount line
        """
        lock_id = self.order_id.order_line.filtered(lambda r: r.sale_line_origin_id == self)
        return len(lock_id) > 0

    @api.model
    def _get_discount_product(self):
        discount_product_str = self.env['ir.config_parameter'].sudo().get_param('sale.discount_product_id')
        discount_product = int(discount_product_str)
        if not discount_product:
            raise UserError('No catalog item defined for discount product. please check the configuration')
        product_id = self.env['product.product'].browse(discount_product)
        return product_id

    def _get_applicable_item_discount(self):
        """
        For a line item, return the applicable discount rules
        """
        self.ensure_one()
        base_domain = [('product_id', '=', self.product_id.id),
                       ('start_date', '<=', fields.Date.today()),
                       ('end_date', '>=', fields.Date.today())]

        non_brand_domain = base_domain.copy()
        non_brand_domain.append(('is_brand_rule', '=', False))
        rule_ids = self.env['sale.line.discount.rule'].search(non_brand_domain)
        rule_ids = rule_ids.filtered(lambda r: r.min_qty <= self.product_uom_qty or r.min_qty == 0)

        brand_id = self.product_id.brand_id
        if brand_id:
            brand_domain = [('start_date', '<=', fields.Date.today()),
                            ('end_date', '>=', fields.Date.today()),
                            ('is_brand_rule', '=', True),
                            ('brand_id', '=', brand_id.id),
                            ('min_amount', '<=', self.price_subtotal)]

            brand_rule_ids = self.env['sale.line.discount.rule'].search(brand_domain)
            if brand_rule_ids:
                rule_ids |= brand_rule_ids
        return rule_ids

    def button_show_discount_formula(self):
        self.ensure_one()
        action = {
            'type': 'ir.actions.act_window.message',
            'title': 'Discount Formula',
            'message': self.discount_formula or "",
            'close_button_title': 'Close',
        }
        return action