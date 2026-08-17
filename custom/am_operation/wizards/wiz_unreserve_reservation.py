from odoo import fields, models


class WizUnreserveReservation(models.TransientModel):
    _name = 'wiz.unreserve.reservation'
    _description = 'Wizard to unreserve a service package reservation'

    reservation_id = fields.Many2one('service.package.reservation', 'Reservation', required=True)
    reason = fields.Char('Reason', required=True)

    def action_confirm(self):
        self.ensure_one()
        self.reservation_id._do_unreserve(reason=self.reason)
