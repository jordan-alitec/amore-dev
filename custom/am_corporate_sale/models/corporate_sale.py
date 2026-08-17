from odoo import api, fields, models, _
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging
import datetime
_logger = logging.getLogger(__name__)


class CorporateSale(models.Model):
    _name = 'corporate.sale'
    _description = 'Corporate Sale'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Name', required=True)
    description = fields.Text('Description')
    amount = fields.Float('Amount', compute='_compute_amount', store=True)
    date_order = fields.Date('Order Date', required=True)
    state = fields.Selection([
        ('new', 'New'),
        ('converted', 'Converted'),
        ('confirmed', 'Confirmed'),
        ('cancel', 'Cancel'),], string='Status', default='new', tracking=True)
    product_id = fields.Many2one('product.product', string='Product', required=True, domain=[('am_type', 'in', ['credit', 'service'])])
    partner_id = fields.Many2one('res.partner', string='Customer')
    service_package_id = fields.Many2one('service.package', string='Service Package')
    credit_package_id = fields.Many2one('credit.package', string='Credit Package')

    @api.depends('product_id')
    def _compute_amount(self):
        for line in self.product_id:
            self.amount = line.list_price

    def button_new(self):
        self.ensure_one()
        self.state = 'new'
        self.partner_id = False

    def button_confirm(self):
        self.ensure_one()
        if self.product_id.am_type not in ['service', 'credit']:
            raise UserError(_('Unable to create a package from this product. Please check the package type'))

        if not self.partner_id:
            raise UserError(_('Missing information: customer'))

        vals = {
            'corp_sale_id': self.id,
            'partner_id': self.partner_id.id,
            'product_id': self.product_id.id,
            'purchase_date': self.date_order,
            'origin': self.name,
            'origin_duration': self.product_id.duration,
            'duration_unit': self.product_id.duration_unit,
            'tendered_amount': 0,
            'unamortized_amount': 0,
            'amount': self.product_id.list_price,
            'original_amount': self.product_id.list_price,
            'class_period_type': self.product_id.class_period_type,
        }
        if self.product_id.am_type == 'credit':
            model_name = 'credit.package'
            vals['package_discount'] = self.product_id.package_discount
            vals['free_credit'] = self.product_id.free_credit
            vals['original_free_credit'] = self.product_id.free_credit

        elif self.product_id.am_type == 'service':
            model_name = 'service.package'
            vals['purchased_qty'] = self.product_id.package_qty
            vals['qty'] = self.product_id.package_qty

        else:
            return

        self.state = 'confirmed'
        if self.product_id.am_type == 'credit':
            if self.credit_package_id:
                self.credit_package_id.update(vals)
                res_id = self.credit_package_id
            else:
                res_id = self.env[model_name].create(vals)
                self.credit_package_id = res_id.id
        else:
            if self.service_package_id:
                self.service_package_id.update(vals)
                res_id = self.service_package_id
            else:
                res_id = self.env[model_name].create(vals)
                self.service_package_id = res_id.id
        action = {
            'type': 'ir.actions.act_window',
            'name': 'New Package',
            'view_mode': 'form',
            'res_model': model_name,
            'views': [(False, 'form')],
            'target': 'current',
            'res_id': res_id.id
        }
        return action

    def button_cancel(self):
        self.ensure_one()
        self.state = 'cancel'
        self.env['wiz.convert.corporate.sale'].search([('corp_sale_id', '=', self.id)]).unlink()

    def button_convert(self):
        self.ensure_one()
        vals = {
            'corp_sale_id': self.id,
            'product_id': self.product_id.id,
            'partner_id': self.partner_id.id,
        }
        wiz_id = self.env['wiz.convert.corporate.sale'].create(vals)
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Convert Corporate Sale',
            'view_mode': 'form',
            'res_model': 'wiz.convert.corporate.sale',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id
        }
        return action