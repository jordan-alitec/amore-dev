# -*- coding: utf-8 -*-

from odoo import fields, models


class AmCustomerVoice(models.Model):
    _name = 'am.customer.voice'
    _description = 'Customer Voice'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'document_datetime desc'
    _rec_name = 'id'

    partner_id = fields.Many2one('res.partner', string='Member', tracking=True)
    subject_id = fields.Many2one('voice.subject', string='Subject', tracking=True)
    document_datetime = fields.Datetime(string='Date', default=fields.Datetime.now, tracking=True)
    message = fields.Text(string='Message', tracking=True)
    active = fields.Boolean('Active', default=True)
    company_id = fields.Many2one('res.company', string='Branch', tracking=True, default=lambda self: self.env.company)
    user_id = fields.Many2one('res.users', string='User', tracking=True)
    state = fields.Selection([
        ('new', 'New'),
        ('closed', 'Closed'),
    ], string='State', default='new', tracking=True)
