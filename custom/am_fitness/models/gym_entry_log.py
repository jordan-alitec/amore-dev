# -*- coding: utf-8 -*-
"""Gym entry log lives in am_fitness so kiosk and monitor share the model without circular deps."""
from odoo import api, fields, models


class GymEntryLog(models.Model):
    _name = 'gym.entry.log'
    _description = 'Gym Entry Log'
    _order = 'entry_time desc'

    partner_id = fields.Many2one('res.partner', string='Member', required=True)
    service_package_id = fields.Many2one('service.package', string='Service Package')
    entry_time = fields.Datetime('Entry Time', default=fields.Datetime.now)
    latitude = fields.Float('Check-in Latitude', digits=(16, 8), default=0)
    longitude = fields.Float('Check-in Longitude', digits=(16, 8), default=0)

    def name_get(self):
        result = []
        for record in self:
            name = "%s - %s" % (record.partner_id.name, fields.Datetime.to_string(record.entry_time))
            result.append((record.id, name))
        return result
