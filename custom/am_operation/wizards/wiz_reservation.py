from odoo import fields, models
from odoo.exceptions import UserError


class WizReservation(models.TransientModel):
    _name = 'wiz.service.package.reservation'
    _description = 'Wizard to create a service package reservation'

    package_id = fields.Many2one('service.package', 'Service Package', required=True)
    note = fields.Char('Note', required=True)

    def action_confirm(self):
        self.ensure_one()
        reservation = self.env['service.package.reservation'].create({
            'package_id': self.package_id.id,
            'name': self.note,
            'qty': 1,
        })
        reservation.button_reserve()
        self.package_id.message_post(body=f'Reservation created: {self.note}')
