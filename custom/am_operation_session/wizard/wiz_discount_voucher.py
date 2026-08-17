from odoo import fields, models


class WizDiscountVoucherList(models.TransientModel):
    _name = 'wiz.discount.voucher.list'
    _description = 'Discount Voucher List'

    session_date = fields.Date('Session Date', readonly=True)
    company_id = fields.Many2one('res.company', 'Branch', readonly=True)
    line_ids = fields.One2many('wiz.discount.voucher.list.line', 'wiz_id', 'Lines')

    def button_print(self):
        self.ensure_one()
        return self.env.ref('am_operation_session.action_report_discount_voucher').report_action(self)


class WizDiscountVoucherListLine(models.TransientModel):
    _name = 'wiz.discount.voucher.list.line'
    _description = 'Discount Voucher List Line'

    wiz_id = fields.Many2one('wiz.discount.voucher.list', ondelete='cascade')
    sale_line_id = fields.Many2one('sale.order.line', 'Sale Order Line')
    order_date = fields.Datetime(related='sale_line_id.order_date', string='Date')
    order_id = fields.Many2one(related='sale_line_id.order_id', string='Order')
    partner_id = fields.Many2one(related='sale_line_id.order_partner_id', string='Customer')
    am_reference = fields.Char(related='sale_line_id.am_reference', string='Reference')
