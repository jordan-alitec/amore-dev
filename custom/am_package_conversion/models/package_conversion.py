from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class PackageConversion(models.Model):
    _name = 'package.conversion'
    _description = 'Package Conversion'
    _rec_name = 'partner_id'

    partner_id = fields.Many2one('res.partner', string='Customer', required=True)
    credit_package_id = fields.Many2one('credit.package', string='Credit Package')
    service_package_id = fields.Many2one('service.package', string='Service Package')
    related_service_package_id = fields.Many2one('service.package', string='Related Service Package',
                                                 help='Used in case the service package has or is a parent package')
    type = fields.Selection([('credit', 'Credit'), ('service', 'Service')], string='Type', default='service')
    to_use_with = fields.Selection([('credit', 'Credit'), ('service', 'Service')], string='To Use With', default='credit')

    amount = fields.Float(string='Converted Amount')
    package_amount = fields.Float(string='Package Amount')
    package_free_credit = fields.Float(string='Package Free Credit')
    package_unamortized_amount = fields.Float(string='Package Unamortized Amount',
                                              help='Snapshot of credit_package.unamortized_amount at conversion time, used to restore on cancel')

    date = fields.Date(string='Date')
    sale_id = fields.Many2one('sale.order', 'Sale Order')
    move_id = fields.Many2one('account.move', string='Journal Entry')

    original_package_state = fields.Char(string='Original Package State', help='Snapshot of the source package state at conversion time, used to restore on cancel')
    original_related_package_state = fields.Char(string='Original Related Package State', help='Snapshot of the related service package state at conversion time, used to restore on cancel')

    top_up = fields.Boolean(string='Top Up', default=False, help='Check this box if the conversion is a top up conversion')

    state = fields.Selection([
        ('draft', 'Draft'),
        ('done', 'Done'),
        ('cancel', 'Cancel'),
    ], string='Status', default='draft')

    def button_confirm(self):
        self.ensure_one()
        # Snapshot the source package state before converting so cancel can restore it
        if self.type == 'credit' and self.credit_package_id:
            self.original_package_state = self.credit_package_id.state
        elif self.type == 'service' and self.service_package_id:
            self.original_package_state = self.service_package_id.state
            if self.related_service_package_id:
                self.original_related_package_state = self.related_service_package_id.state
        self.state = 'done'
        self.date = fields.Date.today()
        self.update_package_confirm()
        # self.confirm_je_conversion()

    def button_cancel(self):
        from_sale_cancel = self.env.context.get('from_sale_cancel', False)
        for rec in self:
            # Skip sale_id check if called from sale order cancellation
            if rec.sale_id and not from_sale_cancel:
                raise UserError('Cannot cancel a conversion that is linked to a sale order line')

            rec.state = 'cancel'
            rec.update_package_cancel()
            if rec.move_id:
                rec.move_id.button_draft()
                rec.move_id.unlink()

    def button_draft(self):
        self.ensure_one()
        self.state = 'draft'

    def confirm_je_conversion(self):
        """
        Confirm the journal entry for conversion
        """
        self.ensure_one()
        package_amount = round(self.package_amount, 2)
        amount = round(self.amount, 2)
        profit = package_amount - amount
        if profit > 0:
            vals = {
                'ref': 'Conversion Profit',
                'date': fields.Date.today(),
                'journal_id': self.env.company.conversion_journal_id.id,
                'line_ids': [
                    (0, 0, {'name': 'Conversion Profit',
                            'account_id': self.env.company.conversion_pl_account_id.id,
                            'credit': profit,}),
                    (0, 0, {'name': 'Recognition of deferred income',
                            'account_id': self.env.company.deferred_revenue_account_id.id,
                            'debit': package_amount}),
                    (0, 0, {'name': 'Contra for conversion',
                            'account_id': self.env.company.conversion_contra_account_id.id,
                            'credit': amount})],
            }
        else:
            vals = {
                'ref': 'Conversion Profit',
                'date': fields.Date.today(),
                'journal_id': self.env.company.conversion_journal_id.id,
                'line_ids': [
                    (0, 0, {'name': 'Recognition of deferred income',
                            'account_id': self.env.company.deferred_revenue_account_id.id,
                            'debit': package_amount}),
                    (0, 0, {'name': 'Contra for conversion',
                            'account_id': self.env.company.conversion_contra_account_id.id,
                            'credit': package_amount})],
            }
        move_id = self.env['account.move'].create(vals)
        move_id.action_post()
        self.move_id = move_id
        return


    def update_package_confirm(self):
        """
        Update the package value, and state after the conversion
        """
        self.ensure_one()
        if self.type == 'credit':
            vals = {
                'state': 'converted',
                'amount': 0,
                'free_credit': 0,
                'unamortized_amount': 0,
            }
            self.credit_package_id.write(vals)

        if self.type == 'service':
            vals = {
                'state': 'converted',
                'unamortized_amount': 0,
            }
            self.service_package_id.write(vals)

            if self.related_service_package_id:
                self.related_service_package_id.write(vals)
        return

    def update_package_cancel(self):
        """
        Update the package value, after the cancellation of a conversion
        """
        self.ensure_one()
        if self.type == 'credit':
            restore_state = self.original_package_state or 'valid'
            vals = {
                'state': restore_state,
                'amount': self.package_amount,
                'free_credit': self.package_free_credit,
                'unamortized_amount': self.package_unamortized_amount,
            }
            self.credit_package_id.write(vals)

        if self.type == 'service':
            restore_state = self.original_package_state or 'valid'
            if not self.related_service_package_id:
                vals = {
                    'state': restore_state,
                    'unamortized_amount': self.package_amount,
                }
                self.service_package_id.write(vals)
            else:
                restore_related_state = self.original_related_package_state or 'valid'
                main_package_id = self.service_package_id.parent_package_id or self.service_package_id
                sub_package_id = self.service_package_id.sub_package_id or self.service_package_id

                main_package_id.write({
                    'state': restore_state,
                    'unamortized_amount': self.package_amount,
                })
                sub_package_id.write({
                    'state': restore_related_state,
                })


    def _create_account_move(self):
        self.ensure_one()
        deferred_revenue_account_id = self.env.company.deferred_revenue_account_id
        contra_account_id = self.env.company.conversion_contra_account_id
        conversion_pl_account_id = self.env.company.conversion_pl_account_id
        conversion_journal_id = self.env.company.conversion_journal_id

        name = 'Service Package %i' % self.id
        if self.type == 'service':
            vals = {
                'ref': name,
                'date': self.date,
                'journal_id': conversion_journal_id.id,
            }

            package_amount = round(self.service_package_id.amount, 2)
            converted_amount = round(self.amount, 2)
            if self.amount > 0:
                line_vals = [
                    (0, 0, {
                        'name': name,
                        'account_id': deferred_revenue_account_id.id,
                        'debit': package_amount,
                        'credit': 0,
                    }),
                    (0, 0, {
                        'name': name,
                        'account_id': conversion_pl_account_id.id,
                        'credit': package_amount - converted_amount
                    }),
                    (0, 0, {
                        'name': name,
                        'partner_id': self.partner_id.id,
                        'account_id': contra_account_id.id,
                        'debit': 0,
                        'credit': converted_amount,
                    })
                ]
            else:
                line_vals = [
                    (0, 0, {
                        'name': name,
                        'account_id': deferred_revenue_account_id.id,
                        'debit': 0,
                        'credit': - self.amount,
                    }), (0, 0, {
                        'name': name,
                        'partner_id': self.partner_id.id,
                        'account_id': contra_account_id.id,
                        'debit': - self.amount,
                        'credit': 0,
                    })
                ]

    def calculate_amount(self):
        #TODO: deprecated, to be removed. It is now handed thru a wizard, and by the method: _calculate_conversion()
        self.ensure_one()
        if self.type == 'credit':
            self.package_amount = self.credit_package_id.amount
            self.amount = self.credit_package_id.amount
            self.package_free_credit = self.credit_package_id.free_credit
        else:
            usage_ids = self.service_package_id.usage_ids
            done_usage_ids = usage_ids.filtered(lambda x: x.state == 'used')
            amount = 0
            for usage in done_usage_ids:
                amount += usage.product_activity_id.default_price * usage.qty

            # Handle the case where there is a sub-package
            if self.related_service_package_id:
                usage_ids = self.related_service_package_id.usage_ids
                done_usage_ids = usage_ids.filtered(lambda x: x.state == 'used')
                for usage in done_usage_ids:
                    amount += usage.product_activity_id.default_price * usage.qty

            if self.related_service_package_id:
                original_amount = self.related_service_package_id.tendered_amount + self.service_package_id.tendered_amount # one of them == 0
                package_amount = self.related_service_package_id.unamortized_amount + self.service_package_id.unamortized_amount
            else:
                original_amount = self.service_package_id.tendered_amount
                package_amount = self.service_package_id.unamortized_amount

            residual = max(original_amount - amount, 0)

            # Finally update the amount, and the package amount
            self.amount = residual
            self.package_amount = package_amount

    @api.model
    def _calculate_conversion(self, credit_package_id, service_package_id, current_type, conversion_type):
        """
        Compute the conversion amount for a package, taking into account if it is for the same type, or to another type
        """

        if current_type == 'credit' and conversion_type == 'same':
            return credit_package_id.unamortized_amount

        if current_type == 'service':
            if service_package_id.division == 'fitness':
                return service_package_id.fitness_package_conversion_values()['remaining_value']

            if service_package_id.sub_package_id or service_package_id.parent_package_id:
                other_id = service_package_id.sub_package_id or service_package_id.parent_package_id
                remaining_qty = min(other_id.qty, service_package_id.qty)

                main_package_id = service_package_id.parent_package_id or service_package_id
                product_id = main_package_id.product_id
                conversion_price = product_id.conversion_base_price
            else:
                remaining_qty = service_package_id.qty
                conversion_price = service_package_id.product_id.conversion_base_price

            used_qty = service_package_id.purchased_qty - remaining_qty
            used_amount = used_qty * conversion_price
            remaining_amount = service_package_id.tendered_amount - used_amount
            return remaining_amount

        if current_type == 'credit' and conversion_type == 'other':
            usage_ids = credit_package_id.usage_ids.filtered(lambda x: x.state == 'used')
            amount = usage_ids and sum([usage.product_activity_id.default_price * usage.qty for usage in usage_ids]) or 0.0
            residual = credit_package_id.tendered_amount - amount
            return max(0, residual)

