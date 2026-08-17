import datetime
from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizardCreateGift(models.TransientModel):
    _name = 'wiz.create.gift'
    _description = 'Wiz Create Gift'

    credit_package_id = fields.Many2one('credit.package', string='Credit Package')
    service_package_id = fields.Many2one('service.package', string='Service Package')
    qty = fields.Integer(string='Quantity', compute='_compute_qty')
    amount = fields.Float('Amount (per gift voucher)')
    line_ids = fields.One2many('wiz.create.gift.line', 'wiz_id', 'Description for the voucher')

    @api.depends('line_ids')
    def _compute_qty(self):
        for rec in self:
            rec.qty = len(rec.line_ids.filtered(lambda r: r.note))

    def action_add_gift(self):
        self.validate_voucher()
        self._create_gift()
        self._deduct_package()
        self._notification_message()
        return

    def _get_expiry_date(self):
        thirty_days = fields.Date.today() + datetime.timedelta(days=30)
        package_expiry_date = self.credit_package_id and self.credit_package_id.expiry_date or (
                    self.service_package_id and self.service_package_id.expiry_date) or fields.Date.today()

        return min(thirty_days, package_expiry_date)

    def validate_voucher(self):
        """
        Verify that the gift vouchers can be created
        """
        if self.credit_package_id:
            if self.amount == 0:
                raise UserError('Amount cannot be zero')

            if self.qty * self.amount > self.credit_package_id.amount:
                raise UserError('Not enough remaining amount in credit package')

        if self.service_package_id:
            if self.qty > self.service_package_id.qty:
                raise UserError('Insufficient remaining quantity in service package')

    def _create_gift(self):
        line_ids = self.line_ids.filtered(lambda r: r.note)
        expiry_date = self._get_expiry_date()
        partner_id = self.credit_package_id and self.credit_package_id.partner_id or self.service_package_id.partner_id
        for line in line_ids:
            vals = {
                'origin_credit_package_id': self.credit_package_id and self.credit_package_id.id,
                'origin_service_package_id': self.service_package_id and self.service_package_id.id,
                'amount': self.credit_package_id and self.amount or 0.0,
                'discount': self.credit_package_id and self.credit_package_id.package_discount or 0.0,
                'expiry_date': expiry_date,
                'name': line.note,
                'origin_partner_id': partner_id and partner_id.id
            }
            res_id = self.env['amore.voucher'].create(vals)
        return

    def _deduct_package(self):
        if self.service_package_id:
            package_qty = self.service_package_id.qty
            self.service_package_id.write({'qty': package_qty - self.qty})

        if self.credit_package_id:
            amount = self.qty * self.amount
            package_amount = self.credit_package_id.amount
            self.credit_package_id.write({'amount': package_amount - amount})
        return

    def _notification_message(self):
        package_id = self.credit_package_id or self.service_package_id
        body = "Gift Voucher Deducted"
        package_id.message_post(body=body, type="note")


class WizardCreateGiftLine(models.TransientModel):
    _name = 'wiz.create.gift.line'
    _description = 'Wiz Create Gift Description'

    wiz_id = fields.Many2one('wiz.create.gift', 'Wizard')
    note = fields.Char('Description')


