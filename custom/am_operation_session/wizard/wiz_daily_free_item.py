from odoo import models, fields, api
from datetime import datetime


class WizDailyFreeItem(models.TransientModel):
    _name = 'wiz.daily.free.item'
    _description = 'Daily Free Item Report'

    report_date = fields.Date('Report Date', required=True, default=fields.Date.context_today)
    company_id = fields.Many2one('res.company', string='Branch', required=True, default=lambda self: self.env.company)
    line_ids = fields.One2many('wiz.daily.free.item.line', 'report_id', string='Lines')

    @api.model
    def default_get(self, fields_list):
        res = super(WizDailyFreeItem, self).default_get(fields_list)
        if 'line_ids' in fields_list:
            report_date = res.get('report_date')
            company_id = res.get('company_id')
            if report_date and company_id:
                # Create datetime range for the report date
                start_datetime = datetime.combine(report_date, datetime.min.time())
                end_datetime = datetime.combine(report_date, datetime.max.time())
                
                # Search for free item lines from discount rules only
                sale_lines = self.env['sale.order.line'].search([
                    ('company_id', '=', company_id),
                    ('order_id.date_order', '>=', start_datetime),
                    ('order_id.date_order', '<=', end_datetime),
                    ('price_unit', '=', 0),
                    ('display_type', '=', False),
                    ('am_line_type', 'in', ['order_discount', 'item_discount', 'category_discount']),
                ])
                
                # Create line commands
                line_vals = [(0, 0, {'sale_line_id': line.id}) for line in sale_lines]
                res['line_ids'] = line_vals
        return res

    def button_confirm(self):
        # TODO: Implement logic later
        pass


class WizDailyFreeItemLine(models.TransientModel):
    _name = 'wiz.daily.free.item.line'
    _description = 'Daily Free Item Line'

    report_id = fields.Many2one('wiz.daily.free.item', string='Report', required=True, ondelete='cascade')
    sale_line_id = fields.Many2one('sale.order.line', string='Sale Order Line')
    order_id = fields.Many2one(related='sale_line_id.order_id', string='Sale Order')
    partner_id = fields.Many2one(related='sale_line_id.order_id.partner_id', string='Member')
    # The line description carries the discount / promo wording for a free item
    # (e.g. "10% off 1 year fitness package"), so it is surfaced as the Discount Name.
    discount_name = fields.Text(related='sale_line_id.name', string='Discount Name')
    product_code = fields.Char(related='sale_line_id.product_id.default_code', string='Product Code')
    product_description = fields.Char(related='sale_line_id.product_id.name', string='Product description')
