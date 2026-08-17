# -*- coding: utf-8 -*-

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class PartnerSuspensionHistory(models.Model):
    _name = 'partner.suspension.history'
    _description = 'Partner Suspension History'
    _order = 'from_date desc'

    partner_id = fields.Many2one('res.partner', string='Partner', required=True, ondelete='cascade')
    from_date = fields.Date(string='From Date', required=True)
    to_date = fields.Date(string='To Date', required=True)
    state = fields.Selection([('done', 'Done'), ('cancelled', 'Cancelled')], string='Status', default='done')
    package_extension_id = fields.Many2one('package.extension', string='Extension Request', ondelete='cascade')
    package_suspension_id = fields.Many2one('package.suspension', string='Suspension Request', ondelete='cascade')

    @api.constrains('from_date', 'to_date')
    def _check_dates(self):
        for record in self:
            if record.from_date and record.to_date and record.from_date > record.to_date:
                raise ValidationError('From date cannot be later than to date.')