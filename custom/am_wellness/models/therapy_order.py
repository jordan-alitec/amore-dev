from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
from datetime import datetime, timedelta
import time
import logging

_logger = logging.getLogger(__name__)
LOCAL_TZ = 8


class TherapyOrder(models.Model):
    _name = 'therapy.order'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Therapy Order'
    _order = 'date desc, id'

    name = fields.Char('Order Reference', required=True, copy=False, readonly=True, index=True, default=lambda self: ('New'))
    partner_id = fields.Many2one('res.partner', 'Member', required=True)
    membership = fields.Char(related='partner_id.membership', string='Membership', store=True)
    date = fields.Datetime('Date')
    note = fields.Text('Note')

    line_ids = fields.One2many('therapy.order.line', 'order_id', 'Therapy Lines', copy=False)
    deduction_line_ids = fields.One2many('therapy.deduction.line', 'order_id', 'Deduction Lines', copy=False)
    state = fields.Selection([('draft', 'New'), ('confirm', 'Deducted'), ('cancel', 'Cancelled')], 'Status',
                             default='draft', tracking=True)
    company_id = fields.Many2one('res.company', 'Company', default=lambda self: self.env.company)

    signed_form = fields.Binary('Signed Form', attachment=True, copy=False)
    filename = fields.Char('Filename', readonly=True, copy=False)

    deductor_id = fields.Many2one('hr.employee', 'Deductor', copy=False)
    deduction_date = fields.Datetime('Deduction Date', copy=False)

    default_therapist_id = fields.Many2one('hr.employee', 'Booked Therapist',
                                           domain="['|', ('job_id.is_therapist','=',True), ('job_id.is_body_therapist','=',True)]")

    ready_for_deduction = fields.Boolean('Ready for Deduction')
    service_booking_count = fields.Integer('Service Bookings', compute='_compute_service_booking_count')

    show_update_deduction = fields.Boolean('Show Update Deduction', compute='_compute_show_update_deduction')

    def _compute_service_booking_count(self):
        for rec in self:
            rec.service_booking_count = self.env['service.booking'].search_count([
                ('therapy_order_id', '=', rec.id)
            ])

    def _compute_show_update_deduction(self):
        is_area_manager = self.env.user.has_group('am_master.group_area_manager')
        today = fields.Date.today()
        for rec in self:
            if rec.state != 'confirm':
                rec.show_update_deduction = False
            elif is_area_manager:
                rec.show_update_deduction = True
            elif rec.deduction_date and rec.deduction_date.date().replace(day=1) == today.replace(day=1):
                rec.show_update_deduction = True
            else:
                rec.show_update_deduction = False

    def action_update_deduction(self):
        self.ensure_one()
        line_vals = [(0, 0, {'therapy_line_id': line.id}) for line in self.line_ids]
        wiz_id = self.env['wiz.update.deduction'].create({
            'therapy_id': self.id,
            'line_ids': line_vals,
        })
        return {
            'type': 'ir.actions.act_window',
            'name': 'Update Deduction',
            'view_mode': 'form',
            'res_model': 'wiz.update.deduction',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id,
        }

    def action_open_service_booking(self):
        self.ensure_one()
        booking_ids = self.env['service.booking'].search([('therapy_order_id', '=', self.id)])
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Service Booking',
            'res_model': 'service.booking',
            'view_mode': 'tree,form',
            'domain': [('id', 'in', booking_ids.ids)],
            'target': 'current',
        }
        if len(booking_ids) == 1:
            action['view_mode'] = 'form'
            action['res_id'] = booking_ids[0].id
        return action

    # UI control fields
    simplified_view = fields.Boolean('Simplified View', default=False)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('therapy.order')
        return super().create(vals_list)

    def show_usage(self):
        record_ids = self.env['package.usage'].search([('therapy_order_id', '=', self.id)])
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Related Package Usage',
            'view_mode': 'form',
            'res_model': 'package.usage',
            'views': [(False, 'tree'), (False, 'form')],
            'target': 'current',
            'domain': [('id', 'in', record_ids.ids)],
        }
        if len(record_ids) == 1:
            action['views'] = [(False, 'form')]
            action['res_id'] = record_ids[0].id
        return action

    def action_after_deductor_verify(self):
        for line in self.deduction_line_ids.filtered(lambda r: r.product_activity_id):
            vals = line._prepare_vals_package_usage()

            deduction_datetime = self.deduction_date or fields.Datetime.now()
            deduction_datetime = deduction_datetime + timedelta(hours=LOCAL_TZ)
            deduction_date = deduction_datetime.date()

            vals['deduction_date'] = deduction_date
            usage_id = self.env['package.usage'].create(vals)
            line.usage_id = usage_id
            usage_id.button_confirm()
            line.usage_id = usage_id
            line.amount = -usage_id.amount

    def action_confirm(self):
        self.ensure_one()
        self.check_deduction()
        self.button_remove_unassigned()
        res_id = self.env['wiz.deductor.verify'].create({'therapy_id': self.id})
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Select Deductor',
            'view_mode': 'form',
            'res_model': 'wiz.deductor.verify',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': res_id.id,
        }
        return action

    def action_cancel(self):
        self.ensure_one()
        self.state = 'cancel'
        usage_ids = self.env['package.usage'].search([('therapy_order_id', '=', self.id), ('state', '=', 'used')])
        for usage in usage_ids:
            usage.button_cancel()

    def action_draft(self):
        self.ensure_one()
        self.state = 'draft'

    def _compute_activity_domain(self, keyword=None):
        self.ensure_one()
        allowed_service_ids = self.partner_id._get_allowed_service()
        res = [('id', 'in', allowed_service_ids.ids)]
        if keyword:
            add = ['|', ('name', 'ilike', keyword), ('code', 'ilike', keyword)]
            res.extend(add)
        return res

    def button_add_service(self, keyword=None):
        self.ensure_one()
        activity_domain = self._compute_activity_domain(keyword=keyword)
        activity_ids = self.env['product.activity'].search(activity_domain)
        vals = {
            'therapy_id': self.id,
            'line_ids': [(0, 0, {'service_id': a.id}) for a in activity_ids],
        }
        res_id = self.env['wiz.select.service'].create(vals)
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Select Service',
            'view_mode': 'form',
            'res_model': 'wiz.select.service',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': res_id.id,
        }
        return action

    def button_add_all_package(self):
        self.ensure_one()
        vals = []

        # delete all existing and unassigned lines
        to_delete_ids = self.deduction_line_ids.filtered(lambda r: not r.product_activity_id)
        for d in to_delete_ids:
            vals.append((2, d.id, 0))

        service_package_ids = self.partner_id._get_valid_service_package()
        max_sequence = self.deduction_line_ids and max(self.deduction_line_ids.mapped('sequence')) or 0
        sequence = max_sequence + 10

        for s in service_package_ids:
            vals.append((0, 0, { 'type': 'service',
                                 'combo_package_id': s.combo_package_id.id,
                                 'sequence': sequence,
                                 'package_number': s.name,
                                 'service_package_id': s.id,
                                 'product_id': s.product_id.id,
                                 'purchase_date': s.purchase_date,
                                 'expiry_date': s.expiry_date,
                                 'remaining': s.qty}))
            sequence += 10

        credit_package_ids = self.partner_id._get_valid_credit_package()
        for c in credit_package_ids:
            vals.append((0, 0, {'type': 'credit',
                                'combo_package_id': c.combo_package_id.id,
                                'sequence': sequence,
                                'credit_package_id': c.id,
                                'package_number': c.name,
                                'product_id': c.product_id.id,
                                'purchase_date': c.purchase_date,
                                'expiry_date': c.expiry_date,
                                'remaining': c.amount,
                                'free_credit': c.free_credit,
                                }))
            sequence += 10

        if vals:
            self.deduction_line_ids = vals

    def button_remove_unassigned(self):
        self.ensure_one()
        to_delete_ids = self.deduction_line_ids.filtered(lambda r: not r.product_activity_id)
        to_delete_ids.unlink()
        self.line_renum()

    def button_sign(self):
        res_id = self.env['wiz.therapy.form'].create({'therapy_id': self.id})
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Signature',
            'view_mode': 'form',
            'res_model': 'wiz.therapy.form',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': res_id.id,
        }
        return action


    def line_renum(self):
        sequence = 10
        for line in self.deduction_line_ids:
            line.sequence = sequence
            sequence += 10

    def check_deduction(self):
        self.ensure_one()
        if not self.date:
            raise UserError('Please provide the deduction date')
        # Raise a user error if any service is not assigned to a package
        if any(not l.deduction_line_id for l in self.line_ids):
            unassigned_services = self.line_ids.filtered(lambda l: not l.deduction_line_id)
            service_names = ', '.join(unassigned_services.mapped('product_activity_id.display_name'))
            raise UserError(
                f"The following services are not assigned to any package:\n{service_names}"
            )
        line_to_deduct_ids = self.deduction_line_ids.filtered(lambda r: r.product_activity_id and r.qty > 0)
        if not line_to_deduct_ids:
            raise UserError('No service to deduct')


class TherapyOrderLine(models.Model):
    _name = 'therapy.order.line'
    _description = 'Therapy Order Line'

    order_id = fields.Many2one('therapy.order', 'Order Reference', required=True, ondelete='cascade')
    product_activity_id = fields.Many2one('product.activity', 'Service Code')
    therapist_id = fields.Many2one('hr.employee', 'Therapist',
                                   domain="['|', ('job_id.is_therapist','=',True), ('job_id.is_body_therapist','=',True)]", ondelete='restrict')
    qty = fields.Float('Quantity', default=1)
    note = fields.Text('Note')
    deduction_line_id = fields.Many2one('therapy.deduction.line', 'Deduction Line')
    package_ref = fields.Char(related='deduction_line_id.package_ref', string='Package Ref')


    order_date = fields.Datetime(
        related='order_id.date',
        string='Order Date',
        store=True,
        precompute=True,
    )

    order_state = fields.Selection(
        related='order_id.state',
        string='Order Status',
        store=False,
        search='_search_order_state',
    )

    def _search_order_state(self, operator, value):
        orders = self.env['therapy.order'].search([('state', operator, value)])
        return [('order_id', 'in', orders.ids)]

    def button_remove_deduction(self):
        """
        Remove the link between therapy order line and deduction line
        """
        for record in self:
            if record.deduction_line_id:
                record.deduction_line_id.sudo().unlink()
        return True

    def button_deduction_line(self):
        """
        Open the wizard wiz.service.therapy.package.selection
        """
        self.ensure_one()
        if not self.therapist_id:
            raise UserError('Please provide the therapist')

        line_vals = self._get_applicable_package_vals()
        vals = {
            'therapy_order_id': self.order_id.id,
            'line_ids': line_vals,
            'service_line_id': self.id
        }

        wiz_id = self.env['wiz.service.therapy.package.select'].create(vals)

        action = {
            'type': 'ir.actions.act_window',
            'name': 'Select Package',
            'view_mode': 'form',
            'res_model': 'wiz.service.therapy.package.select',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id,
        }
        return action

    def _get_applicable_package_vals(self):
        """
        Return a dictionary to be used for the lines of wiz.service.therapy.package.select
        if line_vals represents a service package or a credit package that can be used for the product.activity
        """

        start_time = time.time()

        res = []
        partner_id = self.order_id.partner_id
        credit_package_ids = partner_id._get_package_activity('credit', self.product_activity_id)

        service_package_ids = partner_id._get_package_activity('service', self.product_activity_id)
        activity_price = self.product_activity_id.default_price

        for c in credit_package_ids:
            remaining_amount = self._check_estimated_remaining_credit(c)
            package_price = activity_price * (100 - c.package_discount)/100
            if remaining_amount >= package_price:

                package_ref = str(c.id)
                res.append((0, 0, {
                    'combo_package_id': c.combo_package_id.id,
                    'type': 'credit',
                    'member_id': c.partner_id.id,
                    'credit_package_id': c.id,
                    'purchase_date': c.purchase_date,
                    'product_name': c.product_id.name,
                    'product_code': c.product_id.default_code,
                    'package_ref': package_ref,
                    'remaining': remaining_amount}))

        for s in service_package_ids.filtered(lambda r: r.qty > 0):
            remaining_count = self._check_estimated_remaining_service(s)
            if remaining_count >= 1:
                if s.parent_package_id:
                    package_ref = str(s.parent_package_id.id)
                elif s.combo_package_id:
                    package_ref = str(s.combo_package_id.id)
                else:
                    package_ref = str(s.id)

                res.append((0, 0, {
                    'combo_package_id': s.combo_package_id.id,
                    'type': 'service',
                    'service_package_id': s.id,
                    'member_id': s.partner_id.id,
                    'purchase_date': s.purchase_date,
                    'product_name': s.product_id.name,
                    'product_code': s.product_id.default_code,
                    'package_ref': package_ref,
                    'remaining': remaining_count,}))

        execution_time = time.time() - start_time
        _logger.warning(f"List of applicable Package: {execution_time:.4f} seconds")
        
        return res

    def button_delete(self):
        self.ensure_one()
        if self.deduction_line_id:
            raise UserError('Please remove the deduction line first before deleting this therapy line')

        if self.order_id.state != 'draft':
            raise UserError('Only therapy lines in draft state can be deleted')

        self.sudo().unlink()

    def _check_estimated_remaining_credit(self, credit_package_id):
        """
        Given a credit package, loop through the deduction lines in the self. Filter for the deduction lines that are
        using this credit package, and get the minimum of the remaining amount in the selected deduction lines.
        This algorithm will then return the estimated remaining credit after deducting the current line.
        """
        self.ensure_one()
        
        # Loop through deduction lines in the therapy order
        credit_deduction_lines = self.order_id.deduction_line_ids.filtered(
            lambda line: line.type == 'credit' and line.credit_package_id == credit_package_id
        )
        
        # Get the minimum remaining amount from the selected deduction lines
        if credit_deduction_lines:
            remaining_amounts = credit_deduction_lines.mapped('remaining_estimate')
            min_remaining = min(remaining_amounts)
            return min_remaining
        
        # If no deduction lines found, return the original credit package remaining amount
        return credit_package_id.amount + credit_package_id.free_credit

    def _check_estimated_remaining_service(self, service_package_id):
        """
        Given a service package, loop through the deduction lines in the self. Filter for the deduction lines that are
        using this service package, and get the minimum of the remaining amount in the selected deduction lines.
        This algorithm will then return the estimated remaining service count after deducting the current line.
        """
        self.ensure_one()

        # Loop through deduction lines in the therapy order
        service_deduction_lines = self.order_id.deduction_line_ids.filtered(
            lambda line: line.type == 'service' and line.service_package_id == service_package_id
        )

        # Get the minimum remaining amount from the selected deduction lines
        if service_deduction_lines:
            remaining_amounts = service_deduction_lines.mapped('remaining_estimate')
            min_remaining = min(remaining_amounts)
            return min_remaining

        # If no deduction lines found, return the original service package remaining count
        return service_package_id.qty


class TherapyDeductionLine(models.Model):
    _name = 'therapy.deduction.line'
    _description = 'Therapy Deduction Line'
    _order = 'sequence, id'

    sequence = fields.Integer('Sequence', default=10)
    order_id = fields.Many2one('therapy.order', 'Order Reference', required=True, ondelete='cascade', copy=False)

    # Order-related fields
    order_partner_id = fields.Many2one(
        related='order_id.partner_id',
        string="Member",
        store=True, index=True, precompute=True)

    state = fields.Selection(
        related='order_id.state',
        string="Order Status",
        copy=False, store=True, precompute=True)
    #------------------------------

    type = fields.Selection([('service', 'Service'), ('credit', 'Credit')], 'Type', required=True, default='service')

    combo_package_id = fields.Many2one('combo.package', 'Combo Package')
    credit_package_id = fields.Many2one('credit.package', 'Credit Package')
    service_package_id = fields.Many2one('service.package', 'Service Package')
    product_id = fields.Many2one('product.product', 'Package product', required=True, readonly=1)
    package_name = fields.Char(related='product_id.name', string='Package Name', required=True, readonly=1)
    usage_id = fields.Many2one('package.usage', 'Usage', help='This is the usage record')
    description = fields.Text('Description', compute='_compute_description')
    package_code = fields.Char(related='product_id.default_code', string='Package Code', required=True, readonly=1)
    package_number = fields.Char(string='Package Number')
    package_ref = fields.Char('Package Ref', help='This is either the package ID, or the parent package ID (enhanced Package), or the combo package ID')

    product_activity_id = fields.Many2one('product.activity', 'Service Code')

    activity_description = fields.Text('Service')

    purchase_date = fields.Date('Purchase Date')
    expiry_date = fields.Date('Expiry Date')

    remaining = fields.Float('Remaining', help='Before any deduction')
    remaining_estimate = fields.Float('Remaining Estimate', help='For visualisation in the form view')

    free_credit = fields.Float('Free Credit')
    qty = fields.Integer('Quantity')
    base_amount = fields.Float('Base Amount', compute='_compute_amount', store=True)
    amount = fields.Float('Amount', compute='_compute_amount', store=True)
    therapist_id = fields.Many2one('hr.employee', 'Therapist')
    note = fields.Text('Note')

    def _compute_description(self):
        for line in self:
            line.description = f'{line.package_name}'

    def _get_allowed_service(self, keyword=None):
        self.ensure_one()
        if self.type == 'service' and self.service_package_id:
            allowed_service_ids = self.service_package_id.product_id.service_ids
        else:
            if keyword:
                domain = ['|', ('name', 'ilike', keyword), ('code', 'ilike', keyword)]
            else:
                domain = [(1, '=', 1)]
            allowed_service_ids = self.env['product.activity'].search(domain)
        return allowed_service_ids

    def button_select(self, keyword=None):
        """
        Deprecated - to be removed
        """
        self.ensure_one()

        allowed_ids = self._get_allowed_service(keyword=keyword)
        is_credit_package = self.type == 'credit'

        line_vals = [(0, 0, {'service_id': a.id}) for a in allowed_ids]

        if allowed_ids:
            vals = {
                'is_credit_package': is_credit_package,
                'deduction_id': self.id,
                'line_ids': line_vals,
            }
            wiz_id = self.env['wiz.select.deduction.service'].create(vals)
            action = {
                'type': 'ir.actions.act_window',
                'name': 'Select Service',
                'view_mode': 'form',
                'res_model': 'wiz.select.deduction.service',
                'views': [(False, 'form')],
                'target': 'new',
                'res_id': wiz_id.id,
            }
            return action

    @api.depends('type', 'service_package_id', 'credit_package_id', 'product_activity_id', 'qty')
    def _compute_amount(self):
        for line in self.filtered(lambda r: not r.product_activity_id):
            line.amount = 0

        with_activity_ids = self.filtered(lambda r: r.product_activity_id)
        service_line_ids = with_activity_ids.filtered(lambda r: r.type == 'service')
        for line in service_line_ids:
            line.amount = line.service_package_id and float(line.qty) or 0
            line.base_amount = line.amount

        credit_line_ids = with_activity_ids - service_line_ids
        for line in credit_line_ids:
            partner_id = line.credit_package_id.partner_id
            discounted_price = partner_id._get_credit_package_deduction(line.credit_package_id, line.product_activity_id)
            line.amount = discounted_price * line.qty
            line.base_amount = line.product_activity_id.default_price * line.qty

    @api.onchange('product_activity_id')
    def onchange_activity(self):
        for rec in self:
            if rec.product_activity_id:
                rec.qty = 1
            else:
                rec.qty = 0

    def _prepare_vals_package_usage(self):
        self.ensure_one()
        vals = {
            'partner_id': self.order_id.partner_id.id,
            'start_datetime': self.order_id.date,
            'package_type': self.type,
            'qty': self.qty,
            # 'amount': -self.amount,               # Do not pass the amount here, because it will be calculated at confirmation of the usage
            # 'base_amount': -self.base_amount,
            'company_code': self.order_id.company_id.name,
            'product_activity_id': self.product_activity_id.id,
            'credit_package_id': self.credit_package_id and self.credit_package_id.id or False,
            'service_package_id': self.service_package_id and self.service_package_id.id or False,
            'employee_id': self.therapist_id.id,
            'therapy_order_id': self.order_id.id,
            'deductor_id': self.order_id.deductor_id.id,
            'note': self.note,
        }
        return vals

