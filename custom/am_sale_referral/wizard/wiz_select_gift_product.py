# -*- coding: utf-8 -*-
from odoo import fields, models, _
from odoo.exceptions import UserError


class WizSelectGiftProductLine(models.TransientModel):
    _name = 'wiz.select.gift.product.line'
    _description = 'Gift Product Selection Line'

    wiz_id = fields.Many2one('wiz.select.gift.product', ondelete='cascade', required=True)
    product_id = fields.Many2one('product.product', string='Product', required=True, readonly=True)
    product_name = fields.Char(related='product_id.name', readonly=True)
    product_image = fields.Image(related='product_id.image_128', readonly=True)
    selected = fields.Boolean(string='Select', default=False)


class WizSelectGiftProduct(models.TransientModel):
    _name = 'wiz.select.gift.product'
    _description = 'Select Gift Product'

    sale_order_id = fields.Many2one('sale.order', readonly=True, required=True)
    line_ids = fields.One2many('wiz.select.gift.product.line', 'wiz_id', string='Gift Options')
    max_qty = fields.Integer(string='Gifts to Select', default=1)

    # Context: one of these is set depending on the redemption path
    voucher_id = fields.Many2one('referral.voucher', string='Referral Voucher')
    member_voucher_id = fields.Many2one('referral.member.voucher', string='Member Gift Voucher')

    def action_confirm(self):
        self.ensure_one()
        selected_lines = self.line_ids.filtered('selected')
        if not selected_lines:
            raise UserError(_("Please select at least one gift."))
        if len(selected_lines) > self.max_qty:
            raise UserError(_(
                "You may only select %(max)d gift(s). Please deselect %(extra)d item(s).",
                max=self.max_qty,
                extra=len(selected_lines) - self.max_qty,
            ))

        order = self.sale_order_id
        first_line = None
        for line in selected_lines:
            sol = self.env['sale.order.line'].create({
                'order_id': order.id,
                'product_id': line.product_id.id,
                'product_uom_qty': 1,
                'price_unit': 0,
                'line_locked': True,
                'am_line_type': 'referral_gift',
            })
            if not first_line:
                first_line = sol

        if self.voucher_id:
            self.voucher_id.write({
                'state': 'claimed',
                'referrer_sale_line_id': first_line.id if first_line else False,
            })
        elif self.member_voucher_id:
            self.member_voucher_id.write({
                'state': 'claimed',
                'member_sale_line_id': first_line.id if first_line else False,
            })

        return True
