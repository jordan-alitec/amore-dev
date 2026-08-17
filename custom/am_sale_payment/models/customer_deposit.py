# -*- coding: utf-8 -*-
from odoo import api, fields, models

class CustomerDeposit(models.Model):
    _name = 'amore.customer.deposit'
    _description = 'Customer Deposit'

    partner_id = fields.Many2one('res.partner', string='Customer', required=True)
    date = fields.Date(string='Date', default=fields.Date.context_today)
    amount = fields.Float(string='Amount')
    sale_line_id = fields.Many2one('sale.order.line', string='Sale Order Line')
    applied_sale_id = fields.Many2one('sale.order', string='Applied Sale Order')
    state = fields.Selection([
        ('new', 'New'),
        ('cancelled', 'Cancelled'),
        ('refunded', 'Refunded'),
        ('forfeited', 'Forfeited'),
        ('claimed', 'Claimed')
    ], string='Status', default='new')
    note = fields.Text(string='Note')

    def name_get(self):
        if self.env.context.get('show_name_for_selection'):
            return [(rec.id, f"ID: {rec.id}, Date: {rec.date}, Amount: {rec.amount}") for rec in self]
        return super().name_get()
