from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizServiceTherapyPackageSelect(models.TransientModel):
    _name = 'wiz.service.therapy.package.select'
    _description = 'Wizard to select package for therapy service'

    therapy_order_id = fields.Many2one('therapy.order', 'Therapy Order')
    partner_id = fields.Many2one('res.partner', 'Member', related='therapy_order_id.partner_id')
    line_ids = fields.One2many('wiz.service.therapy.package.select.line', 'wiz_id', 'Service Packages')
    service_line_id = fields.Many2one('therapy.order.line', 'Service Line')


class WizServiceTherapyPackageSelectLine(models.TransientModel):
    _name = 'wiz.service.therapy.package.select.line'
    _description = 'Wizard line to select package for therapy service'

    wiz_id = fields.Many2one('wiz.service.therapy.package.select', 'Wizard', ondelete='cascade')
    combo_package_id = fields.Many2one('combo.package', 'Combo Package')
    type = fields.Selection([('service', 'Service'), ('credit', 'Credit')], 'Type')
    member_id = fields.Many2one('res.partner', string='Owner')
    purchase_date = fields.Date('Purchase Date')
    product_name = fields.Char('Product Name')
    product_code = fields.Char('Product Code')
    credit_package_id = fields.Many2one('credit.package', 'Credit Package')
    service_package_id = fields.Many2one('service.package', 'Service Package')
    remaining = fields.Float('Remaining')
    free_credit = fields.Float('Free Credit')
    package_ref = fields.Char('Package Ref')

    def action_select(self):
        """
        Create a deduction line in the therapy order from the values of the selected package
        """
        self.ensure_one()
        vals = self._prepare_deduction_vals()
        deduction_id = self.env['therapy.deduction.line'].create(vals)
        self.wiz_id.service_line_id.deduction_line_id = deduction_id
        amount = deduction_id.amount
        deduction_id.write({'remaining_estimate': self.remaining - amount})
        return

    def _prepare_deduction_vals(self):
        sequence = 10
        package_id = self.type == 'service' and self.service_package_id or self.credit_package_id
        if self.type == 'service':
            if self.service_package_id.parent_package_id:
                package_ref = self.service_package_id.parent_package_id.id
            elif self.service_package_id.combo_package_id:
                package_ref = self.service_package_id.combo_package_id.id
            else:
                package_ref = self.service_package_id.id
        else:
            package_ref = self.credit_package_id.id

        activity_id = self.wiz_id.service_line_id.product_activity_id
        note = self.wiz_id.service_line_id.note
        vals = {
            'order_id': self.wiz_id.therapy_order_id.id,
            'type': self.type,
            'combo_package_id': self.combo_package_id.id,
            'sequence': sequence,
            'package_number': package_id.name,
            'package_ref': package_ref,
            'service_package_id': self.type == 'service' and package_id.id or False,
            'credit_package_id': self.type == 'credit' and package_id.id or False,
            'product_id': package_id.product_id.id,
            'purchase_date': self.purchase_date,
            'expiry_date': package_id.expiry_date,
            'remaining': 0,
            'free_credit': self.credit_package_id and self.credit_package_id.free_credit,
            'therapist_id': self.wiz_id.service_line_id.therapist_id.id,
            'product_activity_id': activity_id.id,
            'activity_description': activity_id.code,
            'note': note,
            'qty': self.wiz_id.service_line_id.qty,
        }
        return vals