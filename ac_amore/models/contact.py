from odoo import models, fields
import logging


class Contact(models.Model):
    _inherit = 'res.partner'

    # External fields
    other_package_ids = fields.One2many(comodel_name='amore.package',
                                        string='Packages',
                                        inverse_name='partner_id',
                                        domain=[('package_type', '!=', 'credit')])
    credit_package_ids = fields.One2many(comodel_name='amore.package',
                                         string='Packages',
                                         inverse_name='partner_id',
                                         domain=[('package_type', '=', 'credit')])

    # class_ids = fields.One2many(comodel_name='amore.class',
    #                             string='Attendance',
    #                             inverse_name='partner_id')

