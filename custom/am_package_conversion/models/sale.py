from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    used_package_conversion_count = fields.Integer('Package conversion', compute='_compute_used_package_conversion_count')

    def _compute_used_package_conversion_count(self):
        for rec in self:
            package_conversion_count = self.env['package.conversion'].search_count([('sale_id', '=', rec.id)])
            rec.used_package_conversion_count = package_conversion_count

    def show_package_conversion(self):
        self.ensure_one()
        record_ids = self.env['package.conversion'].search([('sale_id', '=', self.id)])
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Package Conversions',
            'view_mode': 'form',
            'res_model': 'package.conversion',
            'views': [(False, 'tree'), (False, 'form')],
            'target': 'current',
            'domain': [('id', 'in', record_ids.ids)],
        }
        if len(record_ids) == 1:
            action['views'] = [(False, 'form')]
            action['res_id'] = record_ids[0].id
        return action

    def action_select_package(self):
        self.ensure_one()
        if self.package_simulator_ids.filtered(lambda r: r.is_top_up) and self.am_type != 'booking':
            raise UserError('Only session packages are allowed with a top up conversion')
        return super(SaleOrder, self).action_select_package()

    def action_select_product(self):
        self.ensure_one()
        if self.package_simulator_ids.filtered(lambda r: r.is_top_up):
            raise UserError('Products cannot be bought with a top up conversion')
        return super(SaleOrder, self).action_select_product()

    def _action_cancel(self):
        """
        remove the link with package conversion from sale order line when sale order is cancelled
        """
        # Remove the link to the conversion package
        package_conversion_ids = self.env['package.conversion'].search([('sale_id', 'in', self.ids)])
        if package_conversion_ids:
            package_conversion_ids.write({'sale_id': False})

        res = super(SaleOrder, self)._action_cancel()
        return res

    def update_stop_add_package(self):
        self.ensure_one()
        super(SaleOrder, self).update_stop_add_package()
        if self.package_simulator_ids.filtered(lambda r: r.is_top_up) and self.order_line:
            self.stop_add_package = True


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def _conversion_message(self):
        self.ensure_one()
        package_conversion_ids = self.env['package.conversion'].search([('sale_id', '=', self.order_id.id)])
        if not package_conversion_ids:
            return ''

        msg_lst = []
        for package_conversion in package_conversion_ids:
            if package_conversion.credit_package_id:
                origin_package_id = package_conversion.credit_package_id
                to_add = (origin_package_id.id, origin_package_id.name, package_conversion.amount, origin_package_id.origin)

            elif package_conversion.service_package_id:
                origin_package_id = package_conversion.service_package_id
                to_add = (origin_package_id.id, origin_package_id.name, package_conversion.amount, origin_package_id.origin)
            else:
                to_add = (0, 'Unknown', package_conversion.amount, '')
            msg_lst.append(to_add)

        msg = ''
        for elt in msg_lst:
            id, name, amount, origin = elt
            tmp = f'id: {id}, code: {name}, amount: {amount:,.2f}'
            if origin:
                tmp += f', from: {origin}'
            msg += tmp + '\n'

        msg = msg and 'Converted from:\n' + msg or msg
        return msg

    def prepare_vals_credit_package(self):
        vals = super(SaleOrderLine, self).prepare_vals_credit_package()
        msg = self._conversion_message()
        vals['note'] = msg
        return vals

    def prepare_vals_service_package(self):
        vals = super(SaleOrderLine, self).prepare_vals_service_package()
        msg = self._conversion_message()
        vals['note'] = msg
        return vals

    def prepare_vals_combo_package(self):
        vals = super(SaleOrderLine, self).prepare_vals_combo_package()
        msg = self._conversion_message()
        vals['note'] = msg
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        lines = super(SaleOrderLine, self).create(vals_list)
        lines.mapped('order_id').update_stop_add_package()
        return lines

    def unlink(self):
        orders = self.mapped('order_id')
        res = super(SaleOrderLine, self).unlink()
        for order in orders:
            order.update_stop_add_package()
        return res

