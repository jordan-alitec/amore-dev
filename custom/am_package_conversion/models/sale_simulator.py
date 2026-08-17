from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)
DEFAULT_CONVERT_MIN = 500


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    package_simulator_ids = fields.One2many('package.conversion.simulator', 'sale_id', string='Package Conversion Simulator')
    total_conversion_amount = fields.Float('Total Conversion Amount', compute='_compute_net_payable')
    net_payable_untaxed = fields.Monetary('Net Payable (before GST)', compute='_compute_net_payable')
    net_payable = fields.Monetary('Net Payable', compute='_compute_net_payable')
    net_payable_tax = fields.Monetary('Net Payable Tax', compute='_compute_net_payable')

    applied_service_converted_amount = fields.Float('Applied Service Converted Amount')
    applied_credit_converted_amount = fields.Float('Applied Credit Converted Amount')
    unapplied_service_converted_amount = fields.Float('Unapplied Service Converted Amount')
    unapplied_credit_converted_amount = fields.Float('Unapplied Credit Converted Amount')

    use_conversion = fields.Boolean('Use Conversion')
    has_mixed_divisions = fields.Boolean(compute='_compute_has_mixed_divisions')

    @api.depends('order_line.product_id.division')
    def _compute_has_mixed_divisions(self):
        for rec in self:
            divisions = rec.order_line.mapped('product_id.division')
            divisions = {d for d in divisions if d}
            rec.has_mixed_divisions = len(divisions) > 1

    @api.onchange('use_conversion')
    def _onchange_use_conversion(self):
        if self.use_conversion and not self.division:
            self.use_conversion = False
            return {'warning': {'title': 'Validation Error', 'message': 'Please select a Division first.'}}

        if self.use_conversion and self.order_line:
            invalid_lines = self.order_line.filtered(lambda l: l.product_id.division and l.product_id.division != self.division)
            if invalid_lines:
                self.use_conversion = False
                return {'warning': {'title': 'Validation Error', 'message': 'Some order lines do not match the selected division.'}}
        
        if not self.use_conversion and self.package_simulator_ids:
            self.package_simulator_ids = [(5, 0, 0)]

    @api.depends('applied_service_converted_amount', 'applied_credit_converted_amount', 'amount_untaxed', 'amount_total')
    def _compute_net_payable(self):
        for rec in self:
            total_conversion_amount = rec.applied_service_converted_amount + rec.applied_credit_converted_amount
            rec.total_conversion_amount = total_conversion_amount
            rec.net_payable_untaxed = rec.amount_untaxed - total_conversion_amount
            rec.net_payable = rec.net_payable_untaxed * rec.amount_total / rec.amount_untaxed if rec.amount_untaxed else 0.0
            rec.net_payable_tax = rec.net_payable - rec.net_payable_untaxed

    def action_select_shared_member_package(self):
        """
        Select a credit package owned by a shared partner (family/friend) for a top-up conversion.
        Only packages where the current sale partner is a shared user (not the owner) are shown,
        and only the top-up option is available.
        """
        self.ensure_one()
        if self.package_simulator_ids:
            raise UserError('Remove existing conversions before adding a shared top-up.')

        max_amount_top_up = float(self.env['ir.config_parameter'].sudo().get_param('conversion.top.up.max', '80'))
        res_id = self.env['wiz.select.member.package'].create({
            'sale_id': self.id,
            'shared_top_up_only': True,
        })

        # Find credit packages where the sale partner is listed as a shared user
        credit_package_ids = self.env['credit.package'].search([
            ('shared_partner_ids', 'in', [self.partner_id.id]),
            ('state', 'not in', ['done', 'cancelled', 'converted']),
            ('amount', '>', 0),
            ('product_id.no_conversion_allowed', '=', False),
            '|', ('expiry_date', '=', False), ('expiry_date', '>', fields.Date.today()),
        ])

        for cp in credit_package_ids:
            converted_amount = self.env['package.conversion']._calculate_conversion(cp, False, 'credit', 'other')
            if converted_amount <= max_amount_top_up:
                self.env['wiz.select.member.package.line'].create({
                    'wiz_id': res_id.id,
                    'package_type': 'credit',
                    'credit_package_id': cp.id,
                    'package': cp.id,
                    'product_id': cp.product_id.id,
                    'remaining': cp.amount,
                    'service_converted_amount': 0,
                    'credit_converted_amount': 0,
                    'top_up_allowed': True,
                })

        if not res_id.line_ids:
            raise UserError(
                'No shared credit packages eligible for top-up were found.\n'
                'Packages must have a remaining balance ≤ %s and not be expired or converted.' % max_amount_top_up
            )

        view_id = self.env.ref('am_package_conversion.wiz_select_shared_member_package_view_form').id
        return {
            'type': 'ir.actions.act_window',
            'name': 'Select Shared Package for Top Up',
            'view_mode': 'form',
            'res_model': 'wiz.select.member.package',
            'view_id': view_id,
            'views': [(view_id, 'form')],
            'target': 'new',
            'res_id': res_id.id,
        }

    def action_select_member_package(self):
        self.ensure_one()
        max_amount_top_up = float(self.env['ir.config_parameter'].sudo().get_param('conversion.top.up.max', '80'))
        res_id = self.env['wiz.select.member.package'].create({'sale_id': self.id})
        conversion = self.env['package.conversion']

        # Add credit packages
        credit_package_ids = self.env['credit.package'].search([('partner_id', '=', self.partner_id.id),
                                                                ('state', 'not in', ['done', 'cancelled', 'converted']), ('amount', '>', 0),
                                                                ('product_id.no_conversion_allowed', '=', False),
                                                                '|', ('expiry_date', '=', False), ('expiry_date', '>', fields.Date.today())])
        for cp in credit_package_ids:
            if self.use_conversion and self.division and cp.product_id.division != self.division:
                continue

            credit_converted_amount = conversion._calculate_conversion(cp, False, 'credit', 'same')
            service_converted_amount = conversion._calculate_conversion(cp, False, 'credit', 'other')
            if credit_converted_amount or service_converted_amount:
                self.env['wiz.select.member.package.line'].create({
                    'wiz_id': res_id.id,
                    'package_type': 'credit',
                    'credit_package_id': cp.id,
                    'package': cp.id,
                    'product_id': cp.product_id.id,
                    'remaining': cp.amount,
                    'service_converted_amount': service_converted_amount,
                    'credit_converted_amount': credit_converted_amount,
                    'top_up_allowed': cp.amount <= max_amount_top_up,
                })

        # Add Service Packages
        service_package_ids = self.env['service.package'].search([('partner_id', '=', self.partner_id.id),
                                                                  ('state', 'not in', ['done', 'cancelled', 'converted']),
                                                                  ('qty', '>', 0),
                                                                  ('product_id.no_conversion_allowed', '=', False),
                                                                  '|', ('expiry_date', '=', False), ('expiry_date', '>', fields.Date.today())])

        for sp in service_package_ids:
            if self.use_conversion and self.division and sp.division != self.division:
                continue

            credit_converted_amount = conversion._calculate_conversion(False, sp, 'service', 'other')
            service_converted_amount = conversion._calculate_conversion(False, sp, 'service', 'same')
            # Service Package don't have credit converted amount
            if credit_converted_amount or service_converted_amount:
                self.env['wiz.select.member.package.line'].create({
                    'wiz_id': res_id.id,
                    'package_type': 'service',
                    'service_package_id': sp.id,
                    'package': sp.id,
                    'product_id': sp.product_id.id,
                    'remaining': sp.qty,
                    'service_converted_amount': service_converted_amount,
                    'credit_converted_amount': 0,
                    # 'credit_converted_amount': credit_converted_amount,
                })

        view_id = self.env.ref('am_package_conversion.wiz_select_member_package_view_form').id
        if self.division != 'wellness':
            view_id = self.env.ref('am_package_conversion.wiz_select_member_package_view_form_simple').id

        action = {
            'type': 'ir.actions.act_window',
            'name': 'Select Member Packages',
            'view_mode': 'form',
            'res_model': 'wiz.select.member.package',
            'view_id': view_id,
            'views': [(view_id, 'form')],
            'target': 'new',
            'res_id': res_id.id,
        }
        return action

    def action_convert_package(self):
        """
        Convert the selected packages, validate the conversion, and assign the conversion package to the sale order
        """
        self.ensure_one()
        for rec in self.package_simulator_ids.filtered(lambda r: not r.converted):
            wiz_id = self.env['wiz.package.conversion.type'].create({
                'current_type': rec.credit_package_id and 'credit' or 'service',
                'credit_package_id': rec.credit_package_id and rec.credit_package_id.id or False,
                'service_package_id': rec.service_package_id and rec.service_package_id.id or False})
            if (rec.credit_package_id and rec.to_use_with == 'credit') or (rec.service_package_id and rec.to_use_with == 'service'):
                wiz_id.conversion_type = 'same'
            else:
                wiz_id.conversion_type = 'other'
            conversion_pack_id = not rec.is_top_up and wiz_id._normal_conversion() or wiz_id._top_up_conversion()
            conversion_pack_id.button_confirm()
            conversion_pack_id.sale_id = self
            rec.converted = True
        return

    def action_reverse_conversion(self):
        """
        Reverse the conversion of the selected packages
        """
        self.ensure_one()
        for rec in self.package_simulator_ids.filtered(lambda r: r.converted):
            rec.converted = False
            package_id = rec.credit_package_id or rec.service_package_id
            domain = rec.credit_package_id and [('credit_package_id', '=', package_id.id)] or [('service_package_id', '=', package_id.id)]
            domain = domain + [('state', 'in', ['done'])]
            conversion_package_ids = self.env['package.conversion'].search(domain)
            for conv_pack in conversion_package_ids:
                conv_pack.sale_id = False
                conv_pack.button_cancel()
                conv_pack.unlink()
        self.package_simulator_ids.write({'applied_amount': 0})
        return

    def action_remove_conversion(self):
        """
        Remove the unconverted package from the list
        """
        self.ensure_one()
        for rec in self.package_simulator_ids.filtered(lambda r: not r.converted):
            rec.unlink()
        return

    def action_check_conversion_valid(self):
        self.ensure_one()

        top_up_ids = self.package_simulator_ids.filtered(lambda r: r.is_top_up)
        if len(top_up_ids) > 0 and len(self.package_simulator_ids) != 1:
            raise UserError('You cannot mix a top up conversion with any other conversion')

        if len(self.package_simulator_ids) == 1 and self.package_simulator_ids[0].is_top_up:
            return self.check_for_top_up_conversion()
        else:
            self.check_for_normal_conversion()

    def check_for_top_up_conversion(self):
        package_simulator_id = self.package_simulator_ids[0]

        # Check that there is only one service package used for top up conversion

        if len(self.order_line.filtered(lambda r: r.price_unit > 0)) > 1:
            raise UserError('With a top up conversion, there can only one line in the order')

        sale_line_ids = self.order_line.filtered(lambda r: r.product_id and r.product_id.am_type == 'service')
        ct = len(sale_line_ids)
        if ct > 1:
            raise UserError('Only one package can be used for top up conversion')

        if ct == 1:
            sale_line_id = sale_line_ids[0]
        else:
            raise UserError('No service package found to top up')

        # Verify that the service package has a qty == 1 (it is for a single session
        if sale_line_id.product_id.package_qty != 1 or sale_line_id.product_uom_qty != 1:
            raise UserError('The service package must be for a single session')

        # Calculate the package conversion applied amount
        service_sale_line_total_ids = self.order_line.filtered(lambda r: r.product_id.am_type == 'service')
        service_sale_line_total = service_sale_line_total_ids and sum(
            service_sale_line_total_ids.mapped('price_subtotal')) or 0

        applied_credit_converted_amount = package_simulator_id.converted_amount if package_simulator_id.converted_amount <= service_sale_line_total else service_sale_line_total
        package_simulator_id.applied_amount = applied_credit_converted_amount

        self.unapplied_credit_converted_amount = package_simulator_id.converted_amount - applied_credit_converted_amount
        self.unapplied_service_converted_amount = 0

        self.applied_credit_converted_amount = applied_credit_converted_amount
        self.applied_service_converted_amount = 0

    def check_for_normal_conversion(self):
        self.ensure_one()

        # 1. Calculate initial values
        credit_sale_line_total_ids = self.order_line.filtered(lambda r: r.product_id.am_type == 'credit')
        service_sale_line_total_ids = self.order_line.filtered(lambda r: r.product_id.am_type == 'service')
        credit_sale_line_total = credit_sale_line_total_ids and sum(credit_sale_line_total_ids.mapped('price_subtotal')) or 0
        service_sale_line_total = service_sale_line_total_ids and sum(service_sale_line_total_ids.mapped('price_subtotal')) or 0

        converted_credit_total_ids = self.package_simulator_ids.filtered(lambda r: r.to_use_with == 'credit')
        converted_service_total_ids = self.package_simulator_ids.filtered(lambda r: r.to_use_with == 'service')
        converted_credit_total = converted_credit_total_ids and sum(converted_credit_total_ids.mapped('converted_amount')) or 0
        converted_service_total = converted_service_total_ids and sum(converted_service_total_ids.mapped('converted_amount')) or 0

        convert_min_str = self.env['ir.config_parameter'].sudo().get_param('package.conversion.min')
        convert_min = convert_min_str and float(convert_min_str) or DEFAULT_CONVERT_MIN

        # 2. Calculate the min amount for top up of service package
        sp_unused = True
        remaining_service_purchased = service_sale_line_total
        total_applied_on_service = 0
        for line in converted_service_total_ids:
            package_id = line.service_package_id or line.credit_package_id
            if sp_unused and not package_id.is_unused():
                sp_unused = False
            applied = line.converted_amount if line.converted_amount <= remaining_service_purchased else remaining_service_purchased
            remaining_service_purchased -= applied
            total_applied_on_service += applied
            line.applied_amount = applied

        min_service_package_top_up = not sp_unused and convert_min or 0
        service_top_up = service_sale_line_total - total_applied_on_service
        if service_top_up < min_service_package_top_up:
            raise UserError(f'Minimum purchase of service package should be {min_service_package_top_up}')

        # 3. Calculate the min amount for top up of credit package
        remaining_credit_purchased = credit_sale_line_total
        total_applied_on_credit = 0

        # 3.1. Apply remaining converted amount to be used on service package
        conversion_for_service_used_on_credit_package = False
        for line in converted_service_total_ids.filtered(lambda r: r.converted_amount > r.applied_amount):
            conversion_for_service_used_on_credit_package = True
            unapplied = line.converted_amount - line.applied_amount
            applied = unapplied if unapplied <= remaining_credit_purchased else remaining_credit_purchased
            remaining_credit_purchased -= applied
            line.applied_amount += applied
            total_applied_on_credit += applied

       # 3.2. Apply converted amount to be used on credit package
        cr_unused = True
        for line in converted_credit_total_ids:
            package_id = line.service_package_id or line.credit_package_id
            if cr_unused and not package_id.is_unused():
                cr_unused = False
            applied = line.converted_amount if line.converted_amount <= remaining_credit_purchased else remaining_credit_purchased
            remaining_credit_purchased -= applied
            line.applied_amount = applied
            total_applied_on_credit += applied

        # 3.3. Verification of the minimum purchase of credit package
        credit_top_up = credit_sale_line_total - total_applied_on_credit
        min_credit_package_top_up = (conversion_for_service_used_on_credit_package and not sp_unused) or not cr_unused and convert_min or 0
        if credit_top_up < min_credit_package_top_up:
            msg = (f'You are using a converted service package that has been used to purchase a credit package. The minimum top up is {convert_min}. '
                   f'The current top up is only {credit_top_up}.')
            raise UserError(msg)

        total_unapplied_converted_credit = converted_credit_total_ids and sum(converted_credit_total_ids.mapped(lambda r: r.converted_amount - r.applied_amount)) or 0
        total_unapplied_converted_service = converted_service_total_ids and sum(converted_service_total_ids.mapped(lambda r: r.converted_amount - r.applied_amount)) or 0
        self.unapplied_credit_converted_amount = total_unapplied_converted_credit
        self.unapplied_service_converted_amount = total_unapplied_converted_service

        self.applied_credit_converted_amount = converted_credit_total - total_unapplied_converted_credit
        self.applied_service_converted_amount = converted_service_total - total_unapplied_converted_service

        return


class PackageConversionSimulator(models.Model):
    _name = 'package.conversion.simulator'
    _description = 'Package Conversion Simulator'

    sale_id = fields.Many2one('sale.order', string='Sale Order')
    credit_package_id = fields.Many2one('credit.package', string='Credit Package')
    service_package_id = fields.Many2one('service.package', string='Service Package')
    package = fields.Integer('Package')
    product_id = fields.Many2one('product.product', string='Product')
    product_code = fields.Char(related='product_id.default_code', string='Product Code')
    converted_amount = fields.Float('Converted Amount')
    applied_amount = fields.Float('Applied Amount')
    converted_amount_taxed = fields.Float('Converted Amount (incl. GST)', compute='_compute_taxed_amounts', store=False)
    applied_amount_taxed = fields.Float('Applied Amount (incl. GST)', compute='_compute_taxed_amounts', store=False)
    to_use_with = fields.Selection([('credit', 'Credit'), ('service', 'Service')], string='To Use With')
    is_top_up = fields.Boolean('Is Top Up')
    converted = fields.Boolean('Converted')
    explain_text = fields.Text('Calculation Explanation')

    @api.depends('converted_amount', 'applied_amount', 'sale_id.order_line.tax_id')
    def _compute_taxed_amounts(self):
        for rec in self:
            tax_id = rec.sale_id.order_line.mapped('tax_id')[:1] if rec.sale_id else False
            if tax_id:
                rec.converted_amount_taxed = tax_id.compute_all(rec.converted_amount)['total_included']
                rec.applied_amount_taxed = tax_id.compute_all(rec.applied_amount)['total_included']
            else:
                rec.converted_amount_taxed = rec.converted_amount
                rec.applied_amount_taxed = rec.applied_amount

    def button_unlink(self):
        self.ensure_one()
        self.sale_id.package_simulator_ids.write({'applied_amount': 0})
        self.unlink()

    def button_explain(self):
        self.ensure_one()
        view_id = self.env.ref('am_package_conversion.package_conversion_simulator_explain_form').id
        return {
            'type': 'ir.actions.act_window',
            'name': 'Conversion Explanation',
            'view_mode': 'form',
            'res_model': 'package.conversion.simulator',
            'view_id': view_id,
            'views': [(view_id, 'form')],
            'target': 'new',
            'res_id': self.id,
        }
