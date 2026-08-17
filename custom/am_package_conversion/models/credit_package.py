from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class CreditPackage(models.Model):
    _inherit = 'credit.package'

    converted_package_count = fields.Integer('Converted Package Count', compute='_compute_converted_package_count')
    state = fields.Selection(selection_add=[('converted', 'Converted'), ('cancelled',)])

    def show_source_package(self):
        self.ensure_one()
        sale_id = self.sale_id
        conversion_package_ids = self.env['package.conversion'].search([('sale_id', '=', sale_id.id)])
        credit_package_ids = conversion_package_ids.mapped('credit_package_id')
        service_package_ids = conversion_package_ids.mapped('service_package_id')
        res = []
        for rec in credit_package_ids:
            conversion_id = conversion_package_ids.filtered(lambda r: r.credit_package_id == rec)
            conversion_amount = conversion_id.amount
            vals = {
                'src_credit_package_id': rec.id,
                'dest_credit_package_id': self.id,
                'name': rec.name,
                'type': 'credit',
                'target': 'src',
                'product_id': rec.product_id.id,
                'conversion_amount': conversion_amount,
                'balance': rec.amount,
            }
            res.append(vals)

        for rec in service_package_ids:
            conversion_id = conversion_package_ids.filtered(lambda r: r.service_package_id == rec)
            conversion_amount = conversion_id.amount
            vals = {
                'src_service_package_id': rec.id,
                'dest_credit_package_id': self.id,
                'name': rec.name,
                'type': 'service',
                'target': 'src',
                'product_id': rec.product_id.id,
                'conversion_amount': conversion_amount,
                'balance': rec.qty
            }
            res.append(vals)

        if not res:
            return

        record_ids = self.env['wiz.package.summary'].create(res)
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Source Packages',
            'view_mode': 'form',
            'res_model': 'wiz.package.summary',
            'views': [(False, 'tree')],
            'target': 'current',
            'domain': [('id', 'in', record_ids.ids)],
        }
        return action

    def show_destination_package(self):
        self.ensure_one()
        conversion_package_ids = self.env['package.conversion'].search([('credit_package_id', '=', self.id), ('state', '=', 'done')])
        if not conversion_package_ids:
            return

        if len(conversion_package_ids) > 1:
            raise UserError('Multiple valid converted packages found - Check with the administrator')

        sale_id = conversion_package_ids[0].sale_id
        if not sale_id:
            return

        credit_package_ids = self.env['credit.package'].search([('sale_id', '=', sale_id.id)])
        service_package_ids = self.env['service.package'].search([('sale_id', '=', sale_id.id)])
        res = []
        for rec in credit_package_ids:
            conversion_id = conversion_package_ids.filtered(lambda r: r.credit_package_id == rec)
            conversion_amount = conversion_id.amount
            vals = {
                'src_credit_package_id': self.id,
                'dest_credit_package_id': rec.id,
                'name': rec.name,
                'type': 'credit',
                'target': 'dest',
                'product_id': rec.product_id.id,
                'conversion_amount': conversion_amount
            }
            res.append(vals)

        for rec in service_package_ids:
            conversion_id = conversion_package_ids.filtered(lambda r: r.service_package_id == rec)
            conversion_amount = conversion_id.amount
            vals = {
                'src_credit_package_id': self.id,
                'dest_service_package_id': rec.id,
                'name': rec.name,
                'type': 'service',
                'target': 'dest',
                'product_id': rec.product_id.id,
                'conversion_amount': conversion_amount
            }
            res.append(vals)

        summary_ids = self.env['wiz.package.summary'].create(res)

        action = {
            'type': 'ir.actions.act_window',
            'name': 'Destination Package(s)',
            'view_mode': 'form',
            'res_model': 'wiz.package.summary',
            'views': [(False, 'tree')],
            'target': 'current',
            'domain': [('id', 'in', summary_ids.ids)],
        }
        return action


    def _compute_converted_package_count(self):
        for rec in self:
            rec.converted_package_count = self.env['package.conversion'].search_count([('credit_package_id', '=', rec.id)])

    def show_converted_package(self):
        self.ensure_one()
        record_ids = self.env['package.conversion'].search([('credit_package_id', '=', self.id)])
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Package Conversion',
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

    def button_convert_package(self):
        self.ensure_one()
        if not self.allow_conversion():
            raise UserError('Package cannot be converted')

        vals = {
            'current_type': 'credit',
            'credit_package_id': self.id,
        }

        res_id = self.env['wiz.package.conversion.type'].create(vals)
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Convert the Package',
            'view_mode': 'form',
            'res_model': 'wiz.package.conversion.type',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': res_id.id,
        }
        return action

        # vals = {
        #     'credit_package_id': self.id,
        #     'partner_id': self.partner_id.id,
        #     'type': 'credit',
        # }
        # res_id = self.env['package.conversion'].create(vals)
        # res_id.calculate_amount()
        # action = {
        #     'type': 'ir.actions.act_window',
        #     'name': 'Package Conversion',
        #     'view_mode': 'form',
        #     'res_model': 'package.conversion',
        #     'views': [(False, 'form')],
        #     'target': 'current',
        #     'res_id': res_id.id,
        # }
        # return action

    def allow_conversion(self):
        self.ensure_one()
        if self.expiry_date and self.expiry_date < fields.Date.today():
            return False
        converted_count = self.env['package.conversion'].search_count([('credit_package_id', '=', self.id), ('state', '!=', 'cancelled')])
        return converted_count == 0


