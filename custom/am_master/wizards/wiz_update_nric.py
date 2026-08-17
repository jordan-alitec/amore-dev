from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizUpdateNric(models.TransientModel):
    _name = 'wiz.update.nric'
    _description = 'Update NRIC/FIN'

    partner_id = fields.Many2one('res.partner', 'Member')
    nric_fin = fields.Char('NRIC/FIN')

    def action_update_nric(self):
        self.ensure_one()
        if self.partner_id:
            self.partner_id.write({'nric_fin': self.nric_fin})
        return {'type': 'ir.actions.act_window_close'}