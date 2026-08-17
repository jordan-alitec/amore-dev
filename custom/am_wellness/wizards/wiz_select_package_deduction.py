from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizSelectPackageDeduction(models.TransientModel):
    _name = 'wiz.select.package.deduction'
    _description = 'Wizard to select package for deduction'
    _rec_name = 'partner_id'

    therapy_order_id = fields.Many2one('therapy.order', 'Therapy Order')
    partner_id = fields.Many2one('res.partner', 'Member', related='therapy_order_id.partner_id')
    membership = fields.Char(related='partner_id.membership', string='Membership')
    service_package_ids = fields.One2many('wiz.select.service.package', 'wiz_id', 'Service Packages')
    credit_package_ids = fields.One2many('wiz.select.credit.package', 'wiz_id', 'Credit Packages')

    def action_select(self):
        self.ensure_one()
        res = []
        for line in self.service_package_ids.filtered(lambda r: r.selected):
            vals = {
                'type': 'service',
                'service_package_id': line.package_id.id,
                'product_id': line.package_id.product_id.id,
                'purchase_date': line.package_id.purchase_date,
                'expiry_date': line.package_id.expiry_date,
                'remaining': line.package_id.qty,
            }
            res.append((0, 0, vals))

        for line in self.credit_package_ids.filtered(lambda r: r.selected):
            vals = {
                'type': 'credit',
                'credit_package_id': line.package_id.id,
                'product_id': line.package_id.product_id.id,
                'purchase_date': line.package_id.purchase_date,
                'expiry_date': line.package_id.expiry_date,
                'remaining': line.package_id.amount,
            }
            res.append((0, 0, vals))

        self.therapy_order_id.write({'deduction_line_ids': res})
        return {'type': 'ir.actions.act_window_close'}

class WizSelectServicePackage(models.TransientModel):
    _name = 'wiz.select.service.package'
    _description = 'Wizard line to select service package'

    wiz_id = fields.Many2one('wiz.select.package.deduction', 'Wizard', ondelete='cascade')
    package_id = fields.Many2one('service.package', 'Service Package')
    package_name = fields.Char(related='package_id.product_id.name', string='name')
    package_code = fields.Char(related='package_id.product_id.default_code', string='Code')
    purchase_date = fields.Date(related='package_id.purchase_date', string='Purchase Date')
    expiry_date = fields.Date(related='package_id.expiry_date', string='Expiry Date')
    qty = fields.Integer(related='package_id.qty', string='Remaining Qty')
    selected = fields.Boolean('Selected')


class WizSelectCreditPackage(models.TransientModel):
    _name = 'wiz.select.credit.package'
    _description = 'Wizard line to select credit package'

    wiz_id = fields.Many2one('wiz.select.package.deduction', 'Wizard', ondelete='cascade')
    package_id = fields.Many2one('credit.package', 'Credit Package')
    package_name = fields.Char(related='package_id.product_id.name', string='name')
    package_code = fields.Char(related='package_id.product_id.default_code', string='Code')
    purchase_date = fields.Date(related='package_id.purchase_date', string='Purchase Date')
    expiry_date = fields.Date(related='package_id.expiry_date', string='Expiry Date')
    amount = fields.Float(related='package_id.amount', string='Remaining Amount')
    selected = fields.Boolean('Selected')

