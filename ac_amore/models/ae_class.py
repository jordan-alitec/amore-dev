from odoo import models, fields
import logging


class Class(models.Model):
    _name = 'amore.class'

    partner_ids = fields.Many2many(comodel_name='amore.attendance',
                                   string='Contact')
