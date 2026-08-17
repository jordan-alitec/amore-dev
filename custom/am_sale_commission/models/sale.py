from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    consultant_1_id     = fields.Many2one('hr.employee', string='Consultant 1')
    consultant_2_id     = fields.Many2one('hr.employee', string='Consultant 2')
    therapist_1_id      = fields.Many2one('hr.employee', string='Therapist 1')
    therapist_2_id      = fields.Many2one('hr.employee', string='Therapist 2')

    consultant_ids = fields.Many2many('hr.employee', string='Consultant', compute='_compute_allocated_staff')
    therapist_ids = fields.Many2many('hr.employee', string='Therapist', compute='_compute_allocated_staff')

    show_commission_line_update = fields.Boolean('Show Commission Line Update', compute='_compute_show_commission_line_update')

    @api.depends('order_id.commission_locked', 'order_id.state', 'price_subtotal', 'product_id.earn_commission')
    def _compute_show_commission_line_update(self):
        u = self.env.user
        cap = self.env.ref('am_view_access.cap_pos_commission_lock_month', raise_if_not_found=False)
        is_privileged = (
            u.has_group('am_master.group_branch_manager')
            or u.has_group('base.group_system')
            or (cap and u.has_group('am_view_access.cap_pos_commission_lock_month'))
        )
        for rec in self:
            if not rec.product_id.earn_commission:
                rec.show_commission_line_update = False
            elif rec.order_id.commission_locked or rec.price_subtotal <= 0:
                rec.show_commission_line_update = False
            elif rec.order_id.state in ('sale', 'done') and not is_privileged:
                rec.show_commission_line_update = False
            else:
                rec.show_commission_line_update = True

    @api.depends('consultant_1_id', 'consultant_2_id', 'therapist_1_id', 'therapist_2_id')
    def _compute_allocated_staff(self):
        for rec in self:
            rec.consultant_ids = [(4, rec.consultant_1_id.id), (4, rec.consultant_2_id.id)]
            rec.therapist_ids = [(4, rec.therapist_1_id.id), (4, rec.therapist_2_id.id)]

    def action_commission_update(self):
        if self.order_id.commission_locked == True:
            raise UserError('Unlock Commission has been locked!')
        product = self.product_template_id
        if product.detailed_type == 'service':
            consultant_visible = True
            therapist_visible = product.division == 'wellness'
        else:
            if product.division == 'wellness':
                consultant_visible = False
                therapist_visible = True
            else:
                consultant_visible = True
                therapist_visible = False
        vals = {
            'sale_line_id': self.id,
            'consultant_1_id': self.consultant_1_id.id,
            'consultant_2_id': self.consultant_2_id.id,
            'therapist_1_id': self.therapist_1_id.id,
            'therapist_2_id': self.therapist_2_id.id,
            'consultant': False if self.product_template_id.detailed_type in ['consu','product'] and not self.order_id.commission_locked else True,
            'consultant_visible': consultant_visible,
            'therapist_visible': therapist_visible,
        }
        wiz_id = self.env['wiz.sale.line.commission'].create(vals)
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Assign Therapist and Consultant',
            'view_mode': 'form',
            'res_model': 'wiz.sale.line.commission',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id
        }
        return action

    def _get_commission_base_amount(self):
        """Return the amount used as the commission base for this line. Override to adjust for vouchers."""
        return self.tendered_amount

    def _create_allocation(self, employee_list, sale_type, paid_untaxed_amount=0.0, payment_ids=None):
        """
        create an allocation for commission
        employee_list: list of employee [employee_id]
        commission_rate = float e.g. 30.0 (30%)
        line_amount = float
        """
        self.ensure_one()
        # sale_untaxed_amount = self.order_id.amount_untaxed
        # paid_amount_coef = sale_untaxed_amount and paid_untaxed_amount / sale_untaxed_amount or 0.0

        employee_list = [r for r in employee_list if r]
        employee_count = len(employee_list)
        allocated_amount = employee_count and self._get_commission_base_amount() / employee_count or 0.0

        # paid_amount = allocated_amount * paid_amount_coef
        paid_amount = employee_count and paid_untaxed_amount / employee_count or 0.0

        if allocated_amount > 0 or paid_amount > 0:
            for employee in employee_list:
                
                c_date = fields.Date.context_today(self)
                if payment_ids and payment_ids[:1].date:
                    c_date = payment_ids[:1].date
                    
                vals = {
                    'employee_id': employee.id,
                    'sale_line_id': self.id,
                    'user_id': employee.user_id.id,
                    'allocated_amount': allocated_amount,
                    'paid_amount': paid_amount,
                    'commission_date': c_date,
                    'sale_type': sale_type,
                }
                if payment_ids:
                    vals['payment_ids'] = [(6, 0, payment_ids.ids)]

                commission_line_id = self.env['staff.commission.line'].create(vals)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    commission_locked   = fields.Boolean('Commission Locked', default=False)
    product_net_amount  = fields.Float('Product Net Amount', compute='_compute_net_amount')
    service_net_amount  = fields.Float('Service Net Amount', compute='_compute_net_amount')

    def _is_commission_current_month(self):
        self.ensure_one()
        if not self.date_order:
            return True
        local_order_date = fields.Datetime.context_timestamp(self, self.date_order).date()
        today = fields.Date.context_today(self)
        return local_order_date.year == today.year and local_order_date.month == today.month

    def _check_commission_lock_access(self):
        if self.env.context.get('skip_commission_access_check'):
            return
        for order in self:
            if order._is_commission_current_month():
                if not self.env.user.has_group('am_view_access.cap_pos_commission_lock_month'):
                    raise AccessError('You are not authorised to lock or unlock commission for this month.')
            elif not self.env.user.has_group('am_view_access.cap_pos_commission_lock_after_close'):
                raise AccessError('Only Area Manager and above can lock or unlock commission after month-end closing.')

    def _compute_net_amount(self):
        for rec in self:
            product_line_ids = self.order_line.filtered(
                lambda r: r.product_id.detailed_type in ['product', 'consu'] and r.price_subtotal >= 0)

            discount_line_ids = self.order_line.filtered(lambda r: r.price_subtotal < 0)
            service_line_ids = self.order_line - product_line_ids - discount_line_ids

            total_discount = discount_line_ids and sum(discount_line_ids.mapped('price_subtotal')) or 0
            total_product = product_line_ids and sum(product_line_ids.mapped('price_subtotal')) or 0
            total_service = service_line_ids and sum(service_line_ids.mapped('price_subtotal')) or 0

            discount_for_product = total_discount and total_product / (total_product + total_service) * total_discount or 0
            discount_for_service = total_discount and total_service / (total_product + total_service) * total_discount or 0
            product_net_amount = total_product - discount_for_product
            service_net_amount = total_service - discount_for_service
            rec.product_net_amount = product_net_amount
            rec.service_net_amount = service_net_amount

    def button_commission_lock(self):
        self._check_commission_lock_access()
        self.write({'commission_locked': True})
        self.compute_commission_amount_paid()
        return

    def _action_cancel(self):
        for order in self:
            if order.commission_locked:
                self.env['staff.commission.line'].search([('sale_line_id.order_id', '=', order.id)]).write({'state': 'cancelled'})
        return super()._action_cancel()





    def _create_commission_lines(self, paid_untaxed_amount=0.0, payment_ids=None):
        """
        create commission lines for all sale order lines
        """

        if payment_ids is not None:
            payment_ids = payment_ids.filtered(lambda p: not p.non_commissionable)
            if not payment_ids:
                return
        for rec in self.order_line.filtered(lambda r: r.product_id):
            sale_type = rec.product_id._get_sale_type()

            if rec.product_id.detailed_type in ['product', 'consu']:
                employee_list = [rec.therapist_1_id, rec.therapist_2_id]
                rec._create_allocation(employee_list, sale_type, paid_untaxed_amount=paid_untaxed_amount, payment_ids=payment_ids)

            else: # service

                # Consultant
                consultant_lst = [rec.consultant_1_id, rec.consultant_2_id]
                rec._create_allocation(consultant_lst, sale_type, paid_untaxed_amount=paid_untaxed_amount, payment_ids=payment_ids)

                # Therapist
                therapist_lst = [rec.therapist_1_id, rec.therapist_2_id]
                rec._create_allocation(therapist_lst, sale_type, paid_untaxed_amount=paid_untaxed_amount, payment_ids=payment_ids)
        return


    def button_commission_unlock(self):
        self._check_commission_lock_access()
        for rec in self.order_line:
            self.env['staff.commission.line'].search([('sale_line_id', '=', rec.id)]).write({'state': 'cancelled'})
        self.write({'commission_locked': False})
        return

    @api.onchange('order_line')
    def update_change_commission(self):
        self.env['staff.commission.line'].search([('sale_line_id', '=', False)]).unlink()

    def compute_commission_amount_paid(self):
        """
        Scan all invoice payments for this order and generate incremental commission chunks.
        Uses account.partial.reconcile directly instead of invoice_payments_widget to avoid
        timing issues where the widget cache may not yet reflect the current payment during
        the _compute_payments_widget_reconciled_info trigger.
        """

        for rec in self:
            if not rec.amount_total or not rec.commission_locked:
                continue

            paid_invoice_ids = rec.invoice_ids.filtered(lambda r: r.payment_state in ['paid', 'partial', 'in_payment'])

            # Aggregate applied amounts by payment ID directly from partial reconcile records.
            # This is reliable even when called from inside _compute_payments_widget_reconciled_info,
            # where invoice_payments_widget may be stale for invoices not in the current compute batch.
            payment_applied_amounts = {}
            for inv_id in paid_invoice_ids:
                receivable_lines = inv_id.line_ids.filtered(
                    lambda l: l.account_type in ('asset_receivable', 'liability_payable'))
                partials = receivable_lines.matched_credit_ids | receivable_lines.matched_debit_ids
                for partial in partials:
                    # Identify which side of the partial reconcile is the payment
                    payment_move = None
                    if partial.credit_move_id.payment_id:
                        payment_move = partial.credit_move_id.payment_id
                    elif partial.debit_move_id.payment_id:
                        payment_move = partial.debit_move_id.payment_id
                    if not payment_move:
                        continue
                    pid = payment_move.id
                    applied = partial.amount
                    if applied > 0:
                        payment_applied_amounts[pid] = payment_applied_amounts.get(pid, 0.0) + applied

            for pid, applied_amount in payment_applied_amounts.items():
                payment = self.env['account.payment'].browse(pid)
                if not payment.exists() or payment.non_commissionable:
                    continue
                
                # Verify we have not already chunked this payment ID for this order
                existing_lines = self.env['staff.commission.line'].search([
                    ('sale_line_id.order_id', '=', rec.id),
                    ('payment_ids', 'in', payment.id),
                    ('state', '=', 'normal')
                ], limit=1)
                
                if existing_lines:
                    continue

                if payment.non_commissionable:
                    continue

                tax_id = self.company_id.account_sale_tax_id
                tax_percent = tax_id and tax_id.amount

                applied_amount_untaxed = applied_amount / (100 + tax_percent) * 100

                # percent_paid = applied_amount / (rec.amount_total - rec._non_commissionable_voucher_total())
                # percent_paid = applied_amount / rec._commissionable_voucher_total()
                # paid_untaxed_amount = rec.amount_untaxed * percent_paid

                rec._create_commission_lines(paid_untaxed_amount=applied_amount_untaxed, payment_ids=payment)
