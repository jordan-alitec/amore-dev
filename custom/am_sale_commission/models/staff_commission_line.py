from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
from dateutil.relativedelta import relativedelta
import logging

_logger = logging.getLogger(__name__)

SALE_TYPE = [('wellness_product', 'Wellness Product'),
             ('wellness_package', 'Wellness Package'),
             ('fitness_package', 'Fitness Package'),
             ('fitness_product', 'Fitness Product'),
             ('pt_product', 'PT Product'),
             ('pt_package', 'PT Package'),]

TZ = 8  # Timezone offset for Singapore (UTC+8)

class StaffCommissionLine(models.Model):
    _name = 'staff.commission.line'
    _description = 'Allocated Sale for Commission'

    sale_line_id = fields.Many2one('sale.order.line', string='Sale Line')
    employee_id = fields.Many2one('hr.employee', string='Employee', ondelete='restrict')
    user_id = fields.Many2one('res.users', 'User')
    currency_id = fields.Many2one(related='sale_line_id.currency_id', depends=['sale_line_id.currency_id'], string='Currency')
    allocated_amount = fields.Monetary('Net Allocated Amount')
    paid_amount = fields.Monetary('Paid Amount')
    commission_date = fields.Date('Commission Date', default=fields.Date.context_today)
    state = fields.Selection([('normal', 'Normal'), ('cancelled', 'Cancelled')], string='Status', default='normal')
    date = fields.Date('Date', compute='_compute_date_order', store=True)
    order_id = fields.Many2one('sale.order', string="Order ID", compute='_compute_order_id', store=True)
    partner_id = fields.Many2one('res.partner', related='sale_line_id.order_partner_id', string='Customer')
    sale_type = fields.Selection(SALE_TYPE, string='Sale Type')
    payment_ids = fields.Many2many('account.payment', relation='staff_commission_line_payment_rel',
                                   column1='commission_line_id', column2='payment_id', string='Payments')

    @api.depends('sale_line_id')
    def _compute_order_id(self):
        for rec in self:
            rec.order_id = rec.sale_line_id.order_id.id

    @api.depends('sale_line_id')
    def _compute_date_order(self):
        for rec in self:
            rec.date = (rec.sale_line_id.order_id.date_order + relativedelta(hours=TZ)).date()

    @api.model
    def get_attributed_sale(self, date_from, date_to, employee_id):
        """
        :date_from: date, date_to: date, employee_id: recordset
        give the employee_id, year and month, return the allocated sale for commission"""
        domain = [
            ('commission_date', '>=', date_from),
            ('commission_date', '<=', date_to),
            ('employee_id', '=', employee_id.id),
            ('state', '=', 'normal')
        ]
        res = self.read_group(domain, ['paid_amount'], ['sale_type'], lazy=False)

        sale_type_lst = ['wellness_product', 'wellness_package', 'fitness_package', 'fitness_product', 'pt_product',
                         'pt_package']
        commission_summary = {sale_type: 0.0 for sale_type in sale_type_lst}

        for record in res:
            sale_type = record.get('sale_type', False)
            if not sale_type:
                continue
            commission_summary[sale_type] = record.get('paid_amount', 0.0)

        return commission_summary

