# -*- coding: utf-8 -*-
from odoo import fields, models


class AuthIpMapping(models.Model):
    _name = 'auth.ip.mapping'
    _description = 'IP Address Auto-Login Mapping'

    name = fields.Char('Label')
    ip_address = fields.Char('IP Address', required=True)
    user_id = fields.Many2one('res.users', string='Force User', required=True, ondelete='cascade')
    active = fields.Boolean(default=True)
