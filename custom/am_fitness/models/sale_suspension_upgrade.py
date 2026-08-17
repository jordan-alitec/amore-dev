from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import datetime
import logging
from calendar import monthrange

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    suspended_package_id = fields.Many2one('service.package', string='Suspended Package', help='The package that is being suspended')
    suspension_id = fields.Many2one('package.suspension', string='Package Suspension', help='The suspension record for the suspended package')
    suspension_date_from = fields.Date(string='Suspension From', help='Date from which the package is suspended')
    suspension_date_to = fields.Date(string='Suspension To', help='Date until which the package is suspended')

    upgraded_package_id = fields.Many2one('service.package', string='Upgraded Package', help='The package that is being upgraded')

    # For UI purposes only.
    line_count = fields.Integer(string='Line Count', compute='_compute_line_count')

    def update_stop_add_package(self):
        self.ensure_one()
        super(SaleOrder, self).update_stop_add_package()
        if self.upgraded_package_id or self.suspension_id:
            self.stop_add_package = True

    @api.depends('order_line')
    def _compute_line_count(self):
        for order in self:
            order.line_count = len(order.order_line)

    @api.model
    def _get_suspension_billable_months(self, from_date, to_date):
        """Bill package suspension fees by calendar month or partial month."""
        if not from_date or not to_date:
            raise UserError('Please set a valid suspension period.')
        if to_date < from_date:
            raise UserError('Suspension end date must be on or after the start date.')

        whole_month = (
            from_date.day == 1
            and to_date.day == monthrange(to_date.year, to_date.month)[1]
        )
        if whole_month:
            return (
                (to_date.year - from_date.year) * 12
                + to_date.month
                - from_date.month
                + 1
            )

        return max(1, (to_date - from_date).days // 30 + 1)

    def add_suspension_line(self, from_date, to_date):
        self.ensure_one()

        misc_service_product = self.env['ir.config_parameter'].sudo().get_param('suspension.product')
        if not misc_service_product:
            raise UserError('Package Suspension Product is not configured in the system settings.')

        name = f'Package Suspension from {from_date.strftime("%d/%m/%Y")} to {to_date.strftime("%d/%m/%Y")}'
        number_month = self._get_suspension_billable_months(from_date, to_date)

        line_vals = {
            'product_id': int(misc_service_product),
            'product_uom_qty': number_month,
            'name': name,
        }
        self.write({'order_line': [(0, 0, line_vals)]})
        self.update_stop_add_package()

    def action_confirm(self):
        res = super(SaleOrder, self).action_confirm()

        for rec in self.filtered(lambda r: r.upgraded_package_id):
            rec._fitness_package_upgrade()

        for rec in self.filtered(lambda r: r.suspension_id and r.suspension_id.state != 'done'):
            rec.suspension_id._execute_suspension(test_mode=False)
            rec.suspension_id.state = 'done'

        return res

    def action_cancel(self):
        res = super(SaleOrder, self).action_cancel()

        for rec in self.filtered(lambda r: r.suspension_id and r.suspension_id.state == 'done'):
            rec.suspension_id.button_cancel()

        for rec in self.filtered(lambda r: r.upgraded_package_id):
            package_id = rec.upgraded_package_id
            if package_id:
                if not package_id.expiry_date:
                    state = 'new'
                else:
                    state = fields.Date.today() > package_id.expiry_date and 'extended' or 'valid'
                package_id.state = state
                message = f'Package upgrade via Sale Order {rec.name} has been cancelled.'
                package_id.message_post(body=message)

        return res

    def _fitness_package_upgrade(self):
        self.ensure_one()
        if not self.upgraded_package_id:
            return

        upgraded_package_id = self.upgraded_package_id
        order_line = self.order_line.ids
        record_ids = self.env['service.package'].search([('sale_line_id', 'in', order_line)])

        # Multi-branch upgrade: find new package by multi_branch_product_tmpl_id
        target_product = upgraded_package_id.product_id.multi_branch_product_tmpl_id.product_variant_id
        new_package_id = record_ids.filtered(lambda r: r.state == 'new' and r.product_id == target_product)

        if not new_package_id:
            return

        new_package_id.action_validate()
        vals = {
            'expiry_date': upgraded_package_id.expiry_date,
            'additional_days': upgraded_package_id.additional_days,
            'penalty_day': upgraded_package_id.penalty_day if hasattr(upgraded_package_id, 'penalty_day') else 0,
            'qty': upgraded_package_id.qty,
        }

        new_package_id.write(vals)
        message = f'Package upgraded from {upgraded_package_id.id} via Sale Order {self.name}.'
        new_package_id.message_post(body=message)

        # Update the old package to "converted" state
        upgraded_package_id.state = 'converted'
        message = f'Package upgraded to {new_package_id.id} via Sale Order {self.name}.'
        upgraded_package_id.message_post(body=message)
        return
