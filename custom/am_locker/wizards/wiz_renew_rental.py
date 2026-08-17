from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
import logging

_logger = logging.getLogger(__name__)


class WizRenewRental(models.TransientModel):
    _name = 'wiz.renew.rental'
    _description = 'Wizard to Renew Locker Rental'

    locker_id = fields.Many2one(
        'branch.locker',
        string='Locker',
        required=True
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Member',
        required=True
    )
    qty = fields.Integer(
        string='Quantity',
        default=1,
        required=True
    )

    def action_confirm(self):
        user = self.env.user
        if not user.has_group('am_master.group_branch_manager') and not user.has_group('am_master.group_wellness_therapist'):
            raise UserError(_("You do not have permission to confirm locker rental."))
        return self.locker_id.create_order(self.partner_id, self.qty)
