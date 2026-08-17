from odoo import api, fields, models, _
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
from dateutil.relativedelta import relativedelta
import logging

_logger = logging.getLogger(__name__)


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    am_line_type = fields.Selection(selection_add=[('deposit_paid', 'Deposit Paid')], ondelete={'deposit_paid': 'set default'})


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    show_payment_button = fields.Boolean(string='Show Payment', compute='_compute_payment_button')
    in_house_payment = fields.Boolean(string='In-house Payt Plan', default=False, help='In House Payment Plan')
    ihp_id = fields.Many2one('in.house.plan', string='In House Payment Plan', help='In House Payment Plan')
    has_claimable_deposit = fields.Boolean(string='Has Claimable Deposit', compute='_compute_has_claimable_deposit')
    applied_deposit_ids = fields.One2many('amore.customer.deposit', 'applied_sale_id', string='Applied Deposits')
    invoice_remaining_amount = fields.Float(
        string='Invoice remaining amount',
        compute='_compute_invoice_remaining_amount',
    )

    def _commissionable_voucher_total(self):
        """Vouchers representing real customer cash — staff earns commission on these (e.g. deposits)."""
        self.ensure_one()
        res = super(SaleOrder, self)._commissionable_voucher_total()
        if self.applied_deposit_ids:
            res += sum(self.applied_deposit_ids.mapped('amount'))
        return res

    def _compute_payment_button(self):
        for rec in self:
            rec.show_payment_button = rec.state == 'draft' and rec.invoice_count == 0

    @api.depends('invoice_ids.amount_residual', 'invoice_ids.state', 'invoice_ids.move_type')
    def _compute_invoice_remaining_amount(self):
        for order in self:
            invoices = order.invoice_ids.filtered(
                lambda inv: inv.move_type == 'out_invoice' and inv.state == 'posted'
            )
            order.invoice_remaining_amount = sum(invoices.mapped('amount_residual'))

    def button_pay_deposit(self):
        self.ensure_one()
        wizard = self.env['wiz.pay.deposit'].create({'sale_order_id': self.id})
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'wiz.pay.deposit',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }

    @api.depends('partner_id')
    def _compute_has_claimable_deposit(self):
        for rec in self:
            if rec.partner_id:
                deposits = self.env['amore.customer.deposit'].search([
                    ('partner_id', '=', rec.partner_id.id),
                    ('state', '=', 'new'),
                    ('applied_sale_id', '=', False)
                ])
                rec.has_claimable_deposit = bool(deposits)
            else:
                rec.has_claimable_deposit = False

    def update_stop_add_package(self):
        super(SaleOrder, self).update_stop_add_package()
        for order in self:
            if not order.stop_add_package:
                has_deposit_line = any(l.am_line_type == 'deposit_paid' for l in order.order_line)
                if has_deposit_line:
                    order.stop_add_package = True

    def action_apply_deposit(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'wiz.apply.deposit',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_sale_order_id': self.id},
        }

    def action_remove_deposit(self):
        self.ensure_one()
        for deposit in self.applied_deposit_ids:
            deposit.applied_sale_id = False
            deposit.state = 'new'

    def button_payment(self):
        """
        Entry point for the Confirm and Pay button.
        If applicable discounts exist, warn the user first via wiz.message.before.payment.
        Otherwise proceed directly to payment_processing().
        """
        self.ensure_one()

        # if any(line.product_code == 'DEPOSIT' for line in self.line_no_downpayment_ids) or any(line.product_code.lower() == 'deposit' for line in self.line_no_downpayment_ids):
        #     return self.payment_processing()
        # this creates a bug
        converted_lines = self.package_simulator_ids.filtered(
            lambda l: l.converted
        )

        total_applied = sum(converted_lines.mapped('applied_amount'))

        bypass_validation = (
            self.am_type == 'service'
            and any(line.to_use_with == 'credit' for line in converted_lines)
        )

        if not bypass_validation and converted_lines and total_applied <= 0:
            raise UserError(_(
                "The converted package amount cannot be utilised. Please review the conversion before proceeding."
            ))
        # if converted_lines and total_applied <= 0:
        #     raise UserError(_(
        #         "The converted package amount cannot be utilised. Please review the conversion before proceeding."
        #     ))
        applicable = self.get_applicable_discounts()

        if any(applicable.values()):
            wiz = self.env['wiz.message.before.payment'].create({
                'sale_id': self.id
            })

            return {
                'type': 'ir.actions.act_window',
                'name': 'Available Discounts',
                'view_mode': 'form',
                'res_model': 'wiz.message.before.payment',
                'views': [(False, 'form')],
                'target': 'new',
                'res_id': wiz.id,
                'context': {'embedded': True},
            }

        return self.payment_processing()

    def _validate_deliveries(self):
        """
        Validate all pending delivery orders linked to this sale order.
        Forces qty_done = demand, bypasses wizard flow, allows negative stock.

        Uses _action_done() directly instead of button_validate() because
        button_validate() returns wizard action dicts when called server-side —
        those dicts are silently ignored and the picking is never validated.
        """
        pickings = self.picking_ids.filtered(
            lambda p: p.state not in ('done', 'cancel')
        )
        for picking in pickings:
            # Reserve available stock → creates move_line_ids
            picking.action_assign()
            # Set qty_done on reserved move lines
            for ml in picking.move_line_ids:
                ml.qty_done = ml.reserved_uom_qty or ml.move_id.product_uom_qty
            # For moves with no lines (nothing reserved), force-create a line
            for move in picking.move_ids.filtered(
                lambda m: m.state not in ('done', 'cancel') and not m.move_line_ids
            ):
                self.env['stock.move.line'].create({
                    'move_id': move.id,
                    'picking_id': picking.id,
                    'product_id': move.product_id.id,
                    'product_uom_id': move.product_uom.id,
                    'qty_done': move.product_uom_qty,
                    'location_id': move.location_id.id,
                    'location_dest_id': move.location_dest_id.id,
                })
            picking.with_context(skip_immediate=True, skip_sms=True, skip_backorder=True).button_validate()

    def payment_processing(self):
        """
        Open the appropriate payment flow:
        - Standard: open wiz.sale.payment wizard
        - IHP: confirm order and create the instalment plan
        """
        self.ensure_one()
        if not self.in_house_payment:
            vals = self._prepare_payment_wiz_vals()
            wiz_id = self.env['wiz.sale.payment'].create(vals)
            return {
                'type': 'ir.actions.act_window',
                'name': _('Enter Payments'),
                'view_mode': 'form',
                'res_model': 'wiz.sale.payment',
                'views': [(False, 'form')],
                'target': 'new',
                'res_id': wiz_id.id,
            }
        else:
            self.action_confirm()
            self._validate_deliveries()
            return self._create_multiple_down_payment()


    def _prepare_voucher_wiz_vals(self):
        """
        This method is intended to be extended by various voucher modules. e.g. package conversion where each
        package conversion is a voucher. Return the values to be used to create a line in the payment wizard
        [(0, 0, {'journal_id': journal, 'ref': Description, 'amount': amount_after_tax}), ...]
        """
        self.ensure_one()
        res = []
        if self.applied_deposit_ids:
            deposit_total = sum(self.applied_deposit_ids.mapped('amount'))
            if deposit_total:
                deposit_journal = self.company_id.deposit_journal_id
                if not deposit_journal:
                    raise UserError(_(
                        'Deposit Applied Journal is not configured for company %(company)s. '
                        'Please set it in Settings → Companies → Accounting → Customer Deposit.',
                        company=self.company_id.name,
                    ))
                res.append((0, 0, {
                    'journal_id': deposit_journal.id,
                    'amount': deposit_total,
                    'ref': 'Applied Customer Deposit',
                    'am_source': 'deposit',
                }))
        return res

    def _create_multiple_down_payment(self):
        first_invoice_date = fields.Date.today()

        first_invoice_id, lst_invoice_ids, invoice_date = self._create_down_payment_except_last(first_invoice_date)

        # Create the last invoice
        vals = {
            'advance_payment_method': 'delivered',
            'sale_order_ids': [(4, self.id)],
        }
        wiz3_id = self.env['sale.advance.payment.inv'].create(vals)
        invoice3_id = wiz3_id._create_invoices(self)
        invoice3_id.invoice_date = invoice_date
        invoice3_id.invoice_date_due = invoice_date
        invoice3_id.action_post()
        invoice3_id.amount_payable_this_invoice = invoice3_id.amount_total
        invoice3_id.amount_payable_untaxed_this_invoice = invoice3_id.amount_untaxed
        lst_invoice_ids |= invoice3_id

        msg = self.update_invoice_payment_info(lst_invoice_ids)
        lst_invoice_ids.write({'narration': msg})

        # Display the first invoice form view
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Invoice',
            'view_mode': 'form',
            'res_model': 'account.move',
            'views': [(False, 'form')],
            'target': 'current',
            'res_id': first_invoice_id.id
        }
        return action

    def _create_down_payment_except_last(self, first_invoice_date):
        """
        Create a down payment for each line in the in-house payment plan except the last line
        return the first invoice and list of invoices, and the date for the final invoice

        The net_amount (cash instalment base) deducts both non-commissionable vouchers
        (package conversions) and commissionable vouchers (applied deposits), so that
        all vouchers are settled upfront on the first invoice rather than being spread
        across the instalment schedule.
        """
        line_ids = self.ihp_id.line_ids.sorted()
        amount_untaxed = self.amount_untaxed
        conversion_amount = self._non_commissionable_voucher_total()
        deposit_amount = self._commissionable_voucher_total()
        voucher_amount = conversion_amount + deposit_amount
        net_amount = amount_untaxed - voucher_amount

        count = len(line_ids)
        lst_invoice_ids = self.env['account.move']

        # First Invoice — carries the instalment slice of net cash plus all vouchers upfront
        line = line_ids[0]
        first_invoice_amount = line.percentage / 100 * net_amount + voucher_amount
        first_invoice_id = self._create_partial_invoice(first_invoice_date, first_invoice_amount)
        next_invoice_date = first_invoice_date + relativedelta(months=1)
        lst_invoice_ids |= first_invoice_id

        # If there is any voucher (deposit or conversion),
        # - add the payments corresponding to the vouchers and
        # - apply them to the first invoice
        if self._voucher_total():
            voucher_lst = self._prepare_voucher_wiz_vals()
            payment_ids = self.env['account.payment']

            _logger.info(f'voucher data: {voucher_lst}')

            for voucher_data in voucher_lst:
                partner_id = self.partner_id
                vals = voucher_data[2]
                vals['payment_type'] = 'inbound'
                vals['partner_id'] = partner_id.id
                ref = f'Approval: {vals.get("ref", "")} | Last Digits:'
                vals['ref'] = ref
                payment_id = self.env['account.payment'].create(vals)
                payment_id.action_post()
                payment_ids |= payment_id

            aml_ids = self.env['wiz.sale.payment']._get_line_to_reconcile(first_invoice_id, payment_ids)
            self.env['wiz.sale.payment'].reconcile(aml_ids)

        # Other Invoices except last
        for i in range(1, count - 1):
            line = line_ids[i]
            invoice_id = self._create_partial_invoice(next_invoice_date, line.percentage / 100 * net_amount)
            next_invoice_date += relativedelta(months=1)
            lst_invoice_ids |= invoice_id

        return first_invoice_id, lst_invoice_ids, next_invoice_date

    def _get_amount_for_ihp(self):
        """
        Return the total amount for the in-house payment plan
        This method is intended to be extended, typically to add vouchers or package conversion. In such cases,
        the amount for ihp will be lower than the total amount of the sales order
        """
        self.ensure_one()
        amount_total = self.amount_total
        voucher_amount = self._voucher_total()
        # voucher_amount = self.voucher_amount
        tax_ids = self.order_line.mapped('tax_id')
        tax_id = tax_ids[:1]
        if tax_id:
            tax_res = tax_id.compute_all(voucher_amount)
            voucher_after_taxed_amount = tax_res['total_included']
        else:
            voucher_after_taxed_amount = voucher_amount

        return amount_total - voucher_after_taxed_amount

    def _create_invoices(self, grouped=False, final=False, date=None):
        """Set amount_payable_this_invoice to amount_total on invoices created from this sale order."""
        invoices = super()._create_invoices(grouped=grouped, final=final, date=date)
        for invoice in invoices:
            invoice.amount_payable_this_invoice = invoice.amount_total
            invoice.amount_payable_untaxed_this_invoice = invoice.amount_untaxed
        return invoices

    def _create_partial_invoice(self, invoice_date, amount):
        """
        Create a partial invoice for the given amount
        set the invoice date and date due, add reversing lines (for presentation purpose)
        """
        vals = {
            'advance_payment_method': 'fixed',
            'fixed_amount': amount,
            'sale_order_ids': [(4, self.id)],
        }
        wiz_id = self.env['sale.advance.payment.inv'].create(vals)
        invoice_id = wiz_id._create_invoices(self)
        invoice_id.invoice_date = invoice_date
        invoice_id.invoice_date_due = invoice_date

        self._add_all_sale_line_with_reversal(invoice_id)
        invoice_id.action_post()
        invoice_id.amount_payable_this_invoice = invoice_id.amount_total
        invoice_id.amount_payable_untaxed_this_invoice = invoice_id.amount_untaxed
        return invoice_id

    def _prepare_payment_wiz_vals(self):
        self.ensure_one()
        vals = {
            'sale_id': self.id,
            'currency_id': self.currency_id.id,
            'amount': self.amount_total,
        }
        
        if self._voucher_total():
            voucher_vals = self._prepare_voucher_wiz_vals()
            if voucher_vals:
                vals['line_ids'] = voucher_vals

        return vals

    def _add_all_sale_line_with_reversal(self, invoice_id):
        """
        given an invoice:
        - keep in mem the invoice line number
        - add all the sales order line where ordered qty > 0
        - add a reversal line
        - renum the invoice lines, so that the deposit is after the sale order summary
        """
        self.ensure_one()
        # Identify the original invoice lines
        existing_invoice_line_ids = invoice_id.invoice_line_ids

        # Create a dictionary to add new invoice lines
        # All from the sale order
        sale_line_ids = self.order_line.filtered(lambda x: x.product_uom_qty > 0 or (x.display_type != False and x.name != 'Down Payments'))
        vals = []
        for r in sale_line_ids:
            new_vals = {
                'product_id': r.product_id.id,
                'name': r.name,
                'quantity': r.product_uom_qty,
                'price_unit': r.price_unit,
                'discount': r.discount,
            }
            if r.display_type:
                new_vals['display_type'] = r.display_type
            vals.append((0, 0, new_vals))

        # Reverse the newly created lines
        ihp_product_id_str = self.env['ir.config_parameter'].sudo().get_param('am.ihp.product')
        if not ihp_product_id_str:
            raise UserError('In-House Payment Product is not set. Please configure it in Amore Config settings.')
        ihp_product_id = self.env['product.product'].browse(int(ihp_product_id_str))
        if not ihp_product_id.exists():
            raise UserError('In-House Payment Product is not set. Please configure it in Amore Config settings.')

        total_untaxed = self.amount_untaxed
        vals.append((0, 0, {'display_type': 'line_section', 'name': 'Down payment'}))
        vals.append((0, 0, {'product_id': ihp_product_id.id, 'name': ihp_product_id.name, 'quantity': 1, 'price_unit': -total_untaxed}))

        # Create the new lines
        invoice_id.write({'invoice_line_ids': vals})

        # Move the original invoice lines after the new lines
        line_sequence_lst = invoice_id.invoice_line_ids.mapped('sequence')
        next_sequence = max(line_sequence_lst) + 1 if line_sequence_lst else 0
        existing_invoice_line_ids.write({'sequence': next_sequence})

    def update_invoice_payment_info(self, lst_invoice_ids):
        """
        Add payment Schedule information to a list of invoices representing the in-house-payment plan
        """
        self.ensure_one()
        sorted_invoice_ids = lst_invoice_ids.sorted(key=lambda x: x.invoice_date)
        msg = ['Payment Schedule:<br/>']
        for invoice in sorted_invoice_ids:
            msg.append(f'{invoice.invoice_date.strftime("%d/%b/%Y")}: ${invoice.amount_payable_this_invoice:.2f}<br/>')
        msg = ' - '.join(msg)
        return msg


    def action_confirm(self):
        """
        Prevent the confirmation of the sales order if the in-house payment plan is selected and if there is a product
        """
        sale_in_house_payment_ids = self.filtered(lambda x: x.in_house_payment)

        # disallow physical products if there is an in-house payment plan
        order_lines = sale_in_house_payment_ids.mapped('order_line')
        line_with_product_ids = order_lines.filtered(lambda x: x.product_id.detailed_type == 'product' and x.price_subtotal != 0)
        if line_with_product_ids:
            raise UserError('In-house payment plan is not allowed for product')

        # disallow deposit collection with an in-house payment plan
        deposit_line_ids = order_lines.filtered(lambda x: x.am_line_type == 'deposit_paid')
        if deposit_line_ids:
            raise UserError('In-house payment plan is not allowed for deposit collection')

        # Verify that there is a payment plan selected
        no_payment_plan_ids = sale_in_house_payment_ids.filtered(lambda x: not x.ihp_id)
        if no_payment_plan_ids:
            raise UserError('Please select an in-house payment plan')

        res = super(SaleOrder, self).action_confirm()

        # Handle Deposit creation
        for order in self:
            deposit_lines = order.order_line.filtered(lambda l: l.am_line_type == 'deposit_paid')
            for line in deposit_lines:
                note_text = f"created from sale order {order.name} \n, on {fields.Date.context_today(self)} by {self.env.user.name}"
                self.env['amore.customer.deposit'].create({
                    'partner_id': order.partner_id.id,
                    'date': fields.Date.context_today(self),
                    'amount': line.price_unit,
                    'sale_line_id': line.id,
                    'note': note_text,
                    'state': 'new'
                })

        return res

    def _action_cancel(self):
        """
        cancel all invoices, delete all payments (conversion package and other)
        """
        for rec in self:
            invoice_ids = rec.invoice_ids
            for invoice in invoice_ids:
                payment_ids = invoice._get_reconciled_payments()
                payment_ids.action_draft()
                payment_ids.action_cancel()
                # payment_ids.unlink()
            invoice_ids.button_cancel()
            # invoice_ids.unlink()

            # Handle Deposit cancellation
            deposit_ids = self.env['amore.customer.deposit'].search([('sale_line_id', 'in', rec.order_line.ids)])
            for dep in deposit_ids:
                dep.state = 'cancelled'
                note_addition = f"\nCancelled on {fields.Date.context_today(self)} by {self.env.user.name}"
                dep.note = (dep.note or '') + note_addition

            # Handle applied deposits unlink
            for applied_dep in rec.applied_deposit_ids:
                applied_dep.applied_sale_id = False
                applied_dep.state = 'new'

        return super(SaleOrder, self)._action_cancel()

