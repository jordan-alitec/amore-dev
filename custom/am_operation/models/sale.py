from odoo import api, fields, models, _
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
from datetime import datetime, timedelta, date, time
import pytz
import logging

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    partner_id = fields.Many2one(string='Member')
    membership = fields.Char(related='partner_id.membership', string='Membership', store=True, readonly=True)

    product_barcode = fields.Char('Barcode')
    credit_package_count = fields.Integer('Credit Package Count', compute='_compute_package_count')
    service_package_count = fields.Integer('Service Package Count', compute='_compute_package_count')
    combo_package_count = fields.Integer('Combo Package Count', compute='_compute_combo_count')
    discount_unallocated = fields.Float('Unallocated Discount', help='The odd cents of the discount - Not allocated to the lines')

    # Fields for the selection of the product
    pos_categ_id = fields.Many2one('package.pos.category', 'Category')
    am_type = fields.Selection([('service', 'Service Package'),
                                 ('credit', 'Credit Package'),
                                 ('combined', 'Combo Package')], default='service', string="Package Type")
    # am_categ = fields.Selection([('na', 'N/A')], 'Type')
    division = fields.Selection([('wellness', 'Wellness'),
                                 ('fitness', 'Fitness'),
                                 ('pt', 'Personal Trainer')], string='Division')

    name_search = fields.Char('Keyword search')

    # For UI purpose only
    line_no_downpayment_ids = fields.One2many('sale.order.line', 'order_id', string='Order Lines without Downpayment',
                                             domain=['|', ('is_downpayment', '=', False), '&', ('display_type', '!=', False), ('name', 'not ilike', 'Down Payments')])

    stop_add_package = fields.Boolean('Stop Add Package', help='If checked, prevent adding more package to this sale order')
    show_on_hand_quantity = fields.Boolean('Show On Hand Quantity', default=False)

    filtered_product_ids = fields.One2many('sale.filtered.product', 'sale_id', string='Packages')

    @api.model
    def cron_unlink_sale_order(self):
        singapore_tz = pytz.timezone('Asia/Singapore')
        utc_tz = pytz.UTC
        now_sg = datetime.now(singapore_tz)

        previous_day = now_sg.date() - timedelta(days=1)

        start_sg = singapore_tz.localize(
            datetime.combine(previous_day, time.min)
        )
        end_sg = singapore_tz.localize(
            datetime.combine(previous_day + timedelta(days=1), time.min)
        )

        start_utc = start_sg.astimezone(utc_tz).replace(tzinfo=None)
        end_utc = end_sg.astimezone(utc_tz).replace(tzinfo=None)

        companies = self.env['res.company'].search([])

        for company in companies:
            orders = self.with_company(company).search([
                ('company_id', '=', company.id),
                ('state', 'in', ['draft', 'cancel']),
                ('create_date', '>=', start_utc),
                ('create_date', '<', end_utc),
            ])

            for order in orders:

                message = (
                    f"Auto deleted Sale Order\n"
                    f"Partner ID: {order.partner_id.id}\n"
                    f"Partner Name: {order.partner_id.name}\n"
                    f"Order Amount: {order.amount_total}\n"
                    f"Order Date: {order.date_order}\n"
                    f"User: {order.user_id.name}"
                )

                res = self.env['ir.logging'].sudo().create({
                    'name': 'odoo.addons.base.models.ir_cron',
                    'type': 'server',
                    'dbname': self.env.cr.dbname,
                    'level': 'INFO',
                    'message': message,
                    'path': 'sale.order',
                    'func': 'cron_unlink_sale_order',
                    'line': '0',
                })
                order.sudo().unlink()

    def update_stop_add_package(self):
        """
        Update the stop_add_package field
        """
        self.ensure_one()
        self.stop_add_package = False

    def _compute_package_count(self):
        for rec in self:
            line_ids = rec.order_line
            rec.credit_package_count = self.env['credit.package'].search_count([('sale_line_id', 'in', line_ids.ids)])
            rec.service_package_count = self.env['service.package'].search_count([('sale_line_id', 'in', line_ids.ids)])

    def show_credit_package(self):
        """
        Show the credit packages related to this sale order
        """
        self.ensure_one()
        order_line = self.order_line.ids
        record_ids = self.env['credit.package'].search([('sale_line_id', 'in', order_line)])
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Related Credit Package',
            'view_mode': 'form',
            'res_model': 'credit.package',
            'views': [(False, 'tree'), (False, 'form')],
            'target': 'current',
            'domain': [('id', 'in', record_ids.ids)],
        }
        if len(record_ids) == 1:
            action['views'] = [(False, 'form')]
            action['res_id'] = record_ids[0].id
        return action

    def show_service_package(self):
        """
        Show the service packages related to this sale order
        """
        self.ensure_one()
        order_line = self.order_line.ids
        record_ids = self.env['service.package'].search([('sale_line_id', 'in', order_line)])
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Related Service Package',
            'view_mode': 'form',
            'res_model': 'service.package',
            'views': [(False, 'tree'), (False, 'form')],
            'target': 'current',
            'domain': [('id', 'in', record_ids.ids)],
        }
        if len(record_ids) == 1:
            action['views'] = [(False, 'form')]
            action['res_id'] = record_ids[0].id
        return action

    def _compute_combo_count(self):
        for rec in self:
            line_ids = rec.order_line
            service_combo_ids = self.env['service.package'].search([
                ('sale_line_id', 'in', line_ids.ids),
                ('combo_package_id', '!=', False)
            ]).mapped('combo_package_id')

            credit_combo_ids = self.env['credit.package'].search([
                ('sale_line_id', 'in', line_ids.ids),
                ('combo_package_id', '!=', False)
            ]).mapped('combo_package_id')

            all_combo_ids = service_combo_ids | credit_combo_ids
            rec.combo_package_count = len(all_combo_ids)

    def show_combo_package(self):
        self.ensure_one()
        line_ids = self.order_line.ids

        service_combo_ids = self.env['service.package'].search([
            ('sale_line_id', 'in', line_ids),
            ('combo_package_id', '!=', False)
        ]).mapped('combo_package_id')

        credit_combo_ids = self.env['credit.package'].search([
            ('sale_line_id', 'in', line_ids),
            ('combo_package_id', '!=', False)
        ]).mapped('combo_package_id')

        record_ids = service_combo_ids | credit_combo_ids

        action = {
            'type': 'ir.actions.act_window',
            'name': 'Related Combo Packages',
            'view_mode': 'form',
            'res_model': 'combo.package',
            'views': [(False, 'tree'), (False, 'form')],
            'target': 'current',
            'domain': [('id', 'in', record_ids.ids)],
        }

        if len(record_ids) == 1:
            action['views'] = [(False, 'form')]
            action['res_id'] = record_ids[0].id

        return action

    def action_confirm(self):
        """
        Create service package, credit package, or service booking
        """
        for order in self:
            if order.name == 'New':
                company_prefix = order.company_id.company_registry or ''
                if company_prefix:
                    company_prefix = f"{company_prefix}-"

                sequence = self.env['ir.sequence'].next_by_code('sale.order.confirmed') or _("New")
                order.name = f"{company_prefix}{sequence}"

        res = super(SaleOrder, self).action_confirm()

        self.filtered_product_ids.unlink()

        order_line = self.order_line
        self._calculate_line_tendered_amount()

        order_line.sudo().create_service_package()
        order_line.sudo().create_credit_package()
        order_line.sudo().create_combo_package()

        for order in self:
            # Filter for lines with specific package types and price > 0
            # Keys: service, credit, booking (session), combined (combo)
            valid_types = ['service', 'credit', 'booking', 'combined']
            relevant_lines = order.order_line.filtered(lambda l: l.product_id.am_type in valid_types and l.product_id.list_price > 0)
            
            if relevant_lines:
                order.partner_id.package_last_purchase_date = fields.Date.today()

        return res

    def _calculate_line_tendered_amount(self):
        """
        Allocate the tendered amount to all the sale order lines.
        If there is no discount, the tendered amount per line is the same as the amount_untaxed. If there is any order
        discount, the tendered amount per line will include a prorated amount of the order discount.

        in other words, allocate the discount amount (where price_subtotal <0) to the lines (where price_subtotal >=0)
        """
        self.ensure_one()

        amount = self.amount_untaxed
        total_discount_lst = self.order_line.filtered(lambda r: r.price_subtotal < 0).mapped('price_subtotal')
        total_discount = total_discount_lst and sum(total_discount_lst) or 0
        total_without_discount = amount - total_discount    # Remove the discount to get the amount without discount

        _logger.info('Amount: %s', amount)
        _logger.info(total_discount_lst)
        _logger.info('Total discount: %s', total_discount)
        _logger.info('Total without discount: %s', total_without_discount)

        allocated_tendered = self._spread_discount_to_lines(total_without_discount, total_discount)

        # Compute the odd cent for the discount unallocated to the lines
        self.discount_unallocated = total_discount - allocated_tendered

    def _spread_discount_to_lines(self, total_without_discount, total_discount):
        """
        Spread the discount to the lines
        This method is intended to be extended in the sale discount module, to have a more complex allocation
        return the amount allocated, so that the odd cents can be calculated
        """
        self.ensure_one()
        allocated_tendered = 0

        if total_without_discount != 0:
            for line in self.order_line.filtered(lambda r: r.price_subtotal >= 0):
                allocation = round(line.price_subtotal / total_without_discount * total_discount, 2)
                line.tendered_amount = allocation + line.price_subtotal
                allocated_tendered += allocation
        else:
            for line in self.order_line.filtered(lambda r: r.price_subtotal >= 0):
                allocation = line.price_subtotal
                line.tendered_amount = 0
                allocated_tendered += allocation
        return allocated_tendered


    def action_cancel(self):
        res = super(SaleOrder, self).action_cancel()

        self.filtered_product_ids.unlink()

        # Notify in the service booking chatter
        for rec in self:
            booking_id = self.env['service.booking'].search([('name', '=', self.origin)])
            if booking_id:
                msg = "Sale Order %s has been cancelled" % rec.name
                booking_id.message_post(body=msg)

        # Cancel any service package or credit package and add a log note
        for rec in self:
            service_ids = self.env['service.package'].search([('sale_line_id', 'in', rec.order_line.ids), ('state', 'in', ['new', 'valid'])])
            credit_ids = self.env['credit.package'].search([('sale_line_id', 'in', rec.order_line.ids), ('state', 'in', ['new', 'valid'])])
            service_ids.write({
                'state': 'cancelled',
                'qty': 0,
                'purchased_qty': 0
            })
            for service in service_ids:
                service.message_post(body="%s is cancelled" % rec.name)

            credit_ids.write({
                'state': 'cancelled',
                'original_amount': 0.0,
                'amount': 0.0
            })
            for credit in credit_ids:
                credit.message_post(body="%s is cancelled" % rec.name)
        return res

    def _show_cancel_wizard(self):
        """
        Never show the wizard
        """
        return False

    def cron_cancel_unpaid_orders(self):
        """Remove draft/sent quotations during the daily midnight cleanup."""
        domain = [
            ('state', 'in', ['draft', 'sent']),
        ]
        orders = self.search(domain)
        if not orders:
            return

        # Only delete pure quotations. Orders with customer invoices are left untouched.
        to_remove = self.browse()
        for order in orders:
            invoices = order.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice' and m.state != 'cancel')
            if invoices:
                continue
            to_remove |= order

        if to_remove:
            to_remove.unlink()

    def _default_package_domain(self):
        """
        Default domain for the package/product selection
        """
        self.ensure_one()
        pre_domain = self._package_pre_domain_default()
        if self.name_search:
            name_domain = self._package_name_search_domain()
            pre_domain.extend(name_domain)
        return pre_domain

    def _package_pre_domain_default(self):
        self.ensure_one()
        company = self.company_id and self.company_id.id or self.env.company.id
        domain = ['|', ('sale_company_ids', '=', False), ('sale_company_ids', 'in', [company]),
                  ('sale_ok', '=', True)]

        lst = [('am_type', 'am_type'),
               ('division', 'division'),
               ('pos_categ_id', 'pos_categ_id')]

        for field_name in lst:
            field_value = self[field_name[0]]
            if field_value:
                compare = isinstance(field_value,
                                     str) and 'ilike' or '='  # if a string, then use 'ilike' instead of '='
                right_arg = field_name[1][
                            -3:] == '_id' and field_value.id or field_value  # if _id, then compare with the .id
                domain.append((field_name[1], compare, right_arg))
        return domain

    def _package_name_search_domain(self):
        self.ensure_one()
        domain = []
        if self.name_search:
            domain.append('|')
            domain.append(('default_code', 'ilike', self.name_search))
            domain.append(('name', 'ilike', self.name_search))
        return domain

    def action_select_package(self):
        """
        Open a wizard to select a package that will be added to the sale order
        """

        res = self._default_package_domain()
        domain = [('detailed_type', '=', 'service')]
        domain.extend(res)
        return self.open_select_product_wizard(domain=domain, name='Select Package', search_type='service')

    def action_select_product(self):
        """
        Select physical products
        """
        self.am_type = False
        domain = [('detailed_type', 'in', ['consu', 'product'])]
        res = self._default_package_domain()
        domain.extend(res)
        return self.open_select_product_wizard(domain=domain, name='Select Product', search_type='product')


    def open_select_product_wizard(self, domain=None, name='Select Package', keyword=None, search_type='service'):
        """
        open the wizard to select product, from a domain
        """
        self.ensure_one()
        if not domain:
            return

        # Add availability date filter
        today = fields.Date.today()
        domain.extend([
            '|',
            '|',
            ('end_date', '=', False), ('start_date', '=', False),
            '&', ('start_date', '<=', today), ('end_date', '>', today)]
        )

        # Add the lines of the wizard
        line_dct = self._prepare_wiz_sale_package_line_vals(domain)
        cmd = [(5, 0, 0)]
        for vals in line_dct:
            cmd.append((0, 0, vals))

        # open the wizard
        vals = self._prepare_wiz_sale_package_vals()
        vals['line_ids'] = cmd
        vals['keyword'] = keyword
        vals['search_type'] = search_type
        wiz_id = self.env['wiz.sale.package'].create(vals)

        action = {
            'type': 'ir.actions.act_window',
            'name': name,
            'view_mode': 'form',
            'res_model': 'wiz.sale.package',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id
        }
        return action

    def action_clear_select_product(self):
        self.ensure_one()
        self.filtered_product_ids.unlink()
        self.show_on_hand_quantity = False
        return True

    def action_populate_select_product(self):
        self.ensure_one()
        self.show_on_hand_quantity = False
        domain = self._default_package_domain()
        
        # Hard filter for service
        domain.append(('detailed_type', '=', 'service'))

        today = fields.Date.today()
        domain.extend([
            '|',
            '|',
            ('end_date', '=', False), ('start_date', '=', False),
            '&', ('start_date', '<=', today), ('end_date', '>', today)]
        )

        self.filtered_product_ids.unlink()

        line_dct = self._prepare_wiz_sale_package_line_vals(domain)
        cmd = [(0, 0, vals) for vals in line_dct]
        self.write({'filtered_product_ids': cmd})
        return True

    def action_populate_other_product(self):
        self.ensure_one()
        self.show_on_hand_quantity = False

        company = self.company_id.id or self.env.company.id
        domain = ['|', ('sale_company_ids', '=', False), ('sale_company_ids', 'in', [company]),
                  ('am_type', '=', 'other'),
                  ('detailed_type', '=', 'service'),
                  ('sale_ok', '=', True)]

        if self.name_search:
            domain += ['|', ('default_code', 'ilike', self.name_search), ('name', 'ilike', self.name_search)]

        today = fields.Date.today()
        domain.extend([
            '|',
            '|',
            ('end_date', '=', False), ('start_date', '=', False),
            '&', ('start_date', '<=', today), ('end_date', '>', today)]
        )

        self.filtered_product_ids.unlink()

        line_dct = self._prepare_wiz_sale_package_line_vals(domain)
        cmd = [(0, 0, vals) for vals in line_dct]
        self.write({'filtered_product_ids': cmd})
        return True

    def action_populate_add_product(self):
        self.ensure_one()
        self.show_on_hand_quantity = True
        self.am_type = False  # Clear so the UI reflects we are not filtering by package type

        # Build domain manually — intentionally skip am_type so all physical products are shown
        company = self.company_id and self.company_id.id or self.env.company.id
        domain = ['|', ('sale_company_ids', '=', False), ('sale_company_ids', 'in', [company])]

        # Still respect division and pos_categ_id if set
        if self.division:
            domain.append(('division', '=', self.division))
        if self.pos_categ_id:
            domain.append(('pos_categ_id', '=', self.pos_categ_id.id))

        # Name/keyword search
        if self.name_search:
            domain += ['|', ('default_code', 'ilike', self.name_search), ('name', 'ilike', self.name_search)]

        # Hard filter for physical products only
        domain.append(('detailed_type', 'in', ['consu', 'product']))
        domain.append(('sale_ok', '=', True))

        today = fields.Date.today()
        domain.extend([
            '|',
            '|',
            ('end_date', '=', False), ('start_date', '=', False),
            '&', ('start_date', '<=', today), ('end_date', '>', today)]
        )

        self.filtered_product_ids.unlink()

        line_dct = self._prepare_wiz_sale_package_line_vals(domain)
        cmd = [(0, 0, vals) for vals in line_dct]
        self.write({'filtered_product_ids': cmd})
        return True

    def _prepare_wiz_sale_package_vals(self):
        """
        Prepare the dictionary to create a wizard for wiz_sale_package. (no lines). This method is extended in
        the loyalty module
        """
        self.ensure_one()
        vals = {
            'sale_id': self.id
        }
        return vals

    def _prepare_wiz_sale_package_line_vals(self, domain):
        """
        Prepare the vals for the line of the wizard. This method is intended to be extended for the birthday promotion
        """
        product_ids = self.env['product.product'].search(domain)
        vals_lst = [{'product_id': r.id,
                     'qty': 1,
                     'default_code': r.default_code,
                     'name': r.name,
                     'price': r.list_price} for r in product_ids]
        return vals_lst

    def action_admin_fee(self):
        self.ensure_one()
        if self.stop_add_package:
            raise UserError('Cannot add admin fee: this sale order is locked.')
        product_id_str = self.env['ir.config_parameter'].sudo().get_param('misc.admin.fee')
        if not product_id_str:
            raise UserError('No Admin fee Configured, please contact the administrator')
        wiz_id = self.env['wiz.add.admin.fee'].create({'sale_id': self.id})
        return {
            'type': 'ir.actions.act_window',
            'name': 'Add Admin Fee',
            'res_model': 'wiz.add.admin.fee',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id,
        }

    def _get_next_seq(self):
        self.ensure_one()
        seq = self.order_line.mapped('sequence')
        return max(seq) + 1 if seq else 10


    def _commissionable_voucher_total(self):
        """
        To be used in later modules to calculate amount paid thru deposit, or amore internal vouchers
        """
        self.ensure_one()
        return 0

    def _non_commissionable_voucher_total(self):
        """Vouchers drawn from pre-paid credit — staff earns no commission on these (e.g. package conversions)."""
        self.ensure_one()
        return 0

    def _voucher_total(self):
        """
        Total voucher value applied to this order.
        Intended to be extended by voucher modules — prefer overriding
        _commissionable_voucher_total() or _non_commissionable_voucher_total() instead.
        """
        self.ensure_one()
        return self._commissionable_voucher_total() + self._non_commissionable_voucher_total()


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    product_code = fields.Char(related='product_id.default_code', string='Product Code', readonly=True)
    usage_branch_ids = fields.Many2many('res.company', string='Usage Branch(s)', help='The branch where the package will be used. Only for selected service package, and for Fitness')

    am_line_type = fields.Selection([('na', 'N/A')], string='Purpose', default='na')
    line_locked = fields.Boolean('Line locked', default=False)
    am_reference = fields.Char('Reference')

    package_discount = fields.Float('Package Discount (%)', compute='_compute_package_value', store=True)
    package_qty = fields.Integer('Package Qty', compute='_compute_package_value', store=True)
    qty_unit = fields.Selection([
        ('unit', 'Session(s)'),
        ('month', 'Month(s)'),
        ('week', 'Week(s)'),
        ('entry', 'Entry(ies)')], string='Unit', default='month', compute='_compute_package_value', store=True)

    additional_qty = fields.Integer('Additional Qty')
    tendered_amount = fields.Float('Tendered Amount',  help='Amount paid by customer for this line', copy=False)

    am_type = fields.Selection(related='product_id.am_type', string='Package Type')

    # For UI only
    show_add_deduct_button = fields.Boolean('Show Add Deduct Button', compute='_compute_show_add_deduct_button')

    @api.depends('product_id')
    def _compute_package_value(self):
        for rec in self.filtered(lambda r: r.product_id.am_type in ['credit', 'service']):
            product_id = rec.product_id
            if product_id.am_type == 'service':
                rec.package_qty = product_id.package_qty
                rec.qty_unit = product_id.qty_unit
                rec.package_discount = 0
            else:
                rec.package_discount = product_id.package_discount
                rec.package_qty = 0
                rec.qty_unit = False

    @api.depends('order_id.state')
    def _compute_show_add_deduct_button(self):
        for rec in self:
            rec.show_add_deduct_button = rec.order_id.state == 'draft'

    def create_service_package(self):
        to_do_ids = self.filtered(lambda r: r.product_id.am_type == 'service')
        for line in to_do_ids:
            if not line.product_uom_qty:
                continue

            vals = line.prepare_vals_service_package()

            order_date = line.order_id and (line.order_id.date_order + timedelta(hours=8)) or False
            purchase_date = order_date and date(order_date.year, order_date.month, order_date.day) or False

            for i in range(int(line.product_uom_qty)):
                res_id = self.env['service.package'].create(vals)
                res_id.message_post(body=_(
                    "Package created from sale order: <b>%s</b> (ID: %s, Branch ID: %s)"
                ) % (line.order_id.name, line.order_id.id, line.order_id.company_id.id))
                if line.product_id.product_tmpl_id.sub_service_package_id:
                    sub_service_package = line.product_id.product_tmpl_id.sub_service_package_id
                    vals_sub = {
                        'partner_id': line.order_partner_id.id,
                        'class_period_type': line.product_id.class_period_type,
                        'product_id': sub_service_package.id,
                        'qty': sub_service_package.package_qty,
                        'purchased_qty': sub_service_package.package_qty,
                        'purchase_date': purchase_date,
                        'origin_duration': sub_service_package.duration,
                        'duration_unit': sub_service_package.duration_unit,
                        'tendered_amount': 0,
                        'unamortized_amount': 0,
                        'original_amount': sub_service_package.list_price,
                        'amount': sub_service_package.list_price,
                        'origin': line.order_id.name,
                        'sale_line_id': line.id,
                        'parent_package_id': res_id.id
                    }
                    res_id_sub = self.env['service.package'].create(vals_sub)
                    res_id_sub.message_post(body=_(
                        "Package created from sale order: <b>%s</b> (ID: %s, Branch ID: %s)"
                    ) % (line.order_id.name, line.order_id.id, line.order_id.company_id.id))
                    res_id.write({'sub_package_id': res_id_sub.id})

    def create_credit_package(self):
        to_do_ids = self.filtered(lambda r: r.product_id.am_type == 'credit')
        for line in to_do_ids:
            if not line.product_uom_qty:
                continue

            vals = line.prepare_vals_credit_package()
            lst = [vals for i in range(int(line.product_uom_qty))]
            created = self.env['credit.package'].create(lst)
            for pkg in created:
                pkg.message_post(body=_(
                    "Package created from sale order: <b>%s</b> (ID: %s, Branch ID: %s)"
                ) % (line.order_id.name, line.order_id.id, line.order_id.company_id.id))

    def prepare_vals_credit_package(self):
        self.ensure_one()
        line = self
        order_date = line.order_id and (line.order_id.date_order + timedelta(hours=8)) or False
        purchase_date = order_date and date(order_date.year, order_date.month, order_date.day) or False

        amount = line.tendered_amount / line.product_uom_qty
        original_amount = line.price_subtotal / line.product_uom_qty
        vals = {
            'partner_id': line.order_partner_id.id,
            'product_id': line.product_id.id,
            'tendered_amount': amount,
            'unamortized_amount': amount,
            'original_amount': original_amount,
            'amount': original_amount,
            'purchase_date': purchase_date,
            'origin': line.order_id.name,
            'sale_line_id': line.id,
            'origin_duration': line.product_id.duration,
            'package_discount': line.product_id.package_discount,
            'duration_unit': line.product_id.duration_unit,
            'free_credit': line.product_id.free_credit,
            'original_free_credit': line.product_id.free_credit,
            # 'allowed_service_ids': [(4, r.id, 0) for r in line.product_id.service_ids]
        }
        return vals

    def prepare_vals_service_package(self):
        self.ensure_one()
        line = self
        order_date = line.order_id and (line.order_id.date_order + timedelta(hours=8)) or False
        purchase_date = order_date and date(order_date.year, order_date.month, order_date.day) or False

        amount = line.tendered_amount / line.product_uom_qty

        vals = {
            'partner_id': line.order_partner_id.id,
            'product_id': line.product_id.id,
            'class_period_type': line.product_id.class_period_type,
            'qty': line.product_id.package_qty,
            'purchased_qty': line.product_id.package_qty,
            'purchase_date': purchase_date,
            'origin_duration': line.product_id.duration,
            'duration_unit': line.product_id.duration_unit,
            'tendered_amount': amount,
            'unamortized_amount': amount,
            'original_amount': line.product_id.list_price,
            'amount': line.product_id.list_price,
            'origin': line.order_id.name,
            'sale_line_id': line.id,
            'usage_branch_ids': line.usage_branch_ids and [(4, br_id.id, 0) for br_id in line.usage_branch_ids] or False,
        }
        return vals

    def prepare_vals_combo_package(self):
        line = self
        order_date = line.order_id and (line.order_id.date_order + timedelta(hours=8)) or False
        purchase_date = order_date and date(order_date.year, order_date.month, order_date.day) or False
        combo_vals = {
            'partner_id': line.order_partner_id.id,
            'purchase_date': purchase_date,
            'origin': line.order_id.name
        }
        return combo_vals

    def create_combo_package(self):
        to_do_ids = self.filtered(lambda r: r.product_id.am_type == 'combined')
        for line in to_do_ids:
            order_date = line.order_id and (line.order_id.date_order + timedelta(hours=8)) or False
            purchase_date = order_date and date(order_date.year, order_date.month, order_date.day) or False

            service_vals = []; credit_vals = []
            for package_line in line.product_id.package_ids:
                product_tmpl_id = package_line.package_id
                product_id = product_tmpl_id.product_variant_id
                if product_tmpl_id.am_type == 'service':
                    vals = {
                        'partner_id': line.order_partner_id.id,
                        'product_id': product_id.id,
                        'qty': product_id.package_qty,
                        'purchased_qty': product_id.package_qty,
                        'purchase_date': purchase_date,
                        'origin_duration': product_id.duration,
                        'duration_unit': product_id.duration_unit,
                        'tendered_amount': 0,
                        'unamortized_amount': 0,
                        'original_amount': product_id.list_price,
                        'amount': product_id.list_price,
                        'origin': line.order_id.name,
                        'sale_line_id': line.id,
                    }
                    for i in range(int(package_line.qty)):
                        service_vals.append(vals.copy())

                if product_tmpl_id.am_type == 'credit':
                    vals = {
                        'partner_id': line.order_partner_id.id,
                        'product_id': product_id.id,
                        'tendered_amount': 0,
                        'unamortized_amount': 0,
                        'original_amount': 0,
                        'amount': product_id.list_price,
                        'purchase_date': purchase_date,
                        'origin': line.order_id.name,
                        'sale_line_id': line.id,
                        'origin_duration': product_id.duration,
                        'package_discount': product_id.package_discount,
                        'duration_unit': product_id.duration_unit,
                        'free_credit': product_id.free_credit,
                        'original_free_credit': product_id.free_credit,
                    }

                    for i in range(int(package_line.qty)):
                        credit_vals.append(vals.copy())

            # Create a separate combo package for each quantity in the sale order line
            for i in range(int(line.product_uom_qty)):
                # combo_vals = {
                #     'partner_id': line.order_partner_id.id,
                #     'purchase_date': purchase_date,
                #     'origin': line.order_id.name
                # }
                combo_vals = line.prepare_vals_combo_package()
                combo_id = self.env['combo.package'].create(combo_vals)

                service_package_commands = []
                for service_val in service_vals:
                    service_val = service_val.copy()
                    service_val['combo_package_id'] = combo_id.id
                    service_package_commands.append((0, 0, service_val))

                credit_package_commands = []
                for credit_val in credit_vals:
                    credit_val = credit_val.copy()
                    credit_val['combo_package_id'] = combo_id.id
                    credit_package_commands.append((0, 0, credit_val))

                combo_id.write({
                    'service_package_ids': service_package_commands,
                    'credit_package_ids': credit_package_commands,
                })
                log_body = _(
                    "Package created from sale order: <b>%s</b> (ID: %s, Branch ID: %s)"
                ) % (line.order_id.name, line.order_id.id, line.order_id.company_id.id)
                for pkg in combo_id.service_package_ids:
                    pkg.message_post(body=log_body)
                for pkg in combo_id.credit_package_ids:
                    pkg.message_post(body=log_body)
        return

    # def create_service_booking(self):
    #     #TODO: Deprecated - to be removed
    #     to_do_ids = self.filtered(lambda r: r.product_id.am_type == 'booking')
    #     for line in to_do_ids:
    #         existing_booking = self.env['service.booking'].search_count([('sale_line_id', '=', line.id), ('state', '!=', 'cancelled')])
    #         if existing_booking:
    #             continue
    #         service_id = line.product_id.product_activity_id
    #         vals = {
    #             'partner_id': line.order_partner_id.id,
    #             'activity_id': service_id.id,
    #             'origin': line.order_id.name,
    #             'datetime_start': fields.Datetime.now(),
    #             'sale_line_id': line.id,
    #         }
    #         res = self.env['service.booking'].create(vals)

    def button_qty_add(self):
        self.ensure_one()
        if self.line_locked or self.state != 'draft':
            return
        price_unit = self.price_unit
        self.product_uom_qty += 1
        self.price_unit = price_unit  # Keep the price unit unchanged

    def button_qty_deduct(self):
        self.ensure_one()
        if self.line_locked or self.state != 'draft':
            return
        price_unit = self.price_unit
        self.product_uom_qty = max(0, self.product_uom_qty -1)
        self.price_unit = price_unit # Keep the price unit unchanged


    def _calculate_net_amount(self):
        """
        Deprecated (not used anywhere)
        For a singleton, calculate the amount net of any direct discount for a qty =1.
        Direct discount is normally a line discount (% of the price, in the sale order line). But it can also be an
        amount created in another sale order line that is linked this line - See the module am_sale_discount.
        This method is intended to be extended in the sale discount module.
        """
        self.ensure_one()
        return self.price_reduce

    def button_delete(self):
        self.ensure_one()
        self.unlink()
