# -*- coding: utf-8 -*-

from odoo import fields, models


class VoiceSubject(models.Model):
    _name = 'voice.subject'
    _description = 'Voice Subject'
    _order = 'name'

    name = fields.Char('Name', required=True)
    active = fields.Boolean('Active', default=True)
