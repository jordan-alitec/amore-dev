from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    commission_line_ids = fields.Many2many('staff.commission.line', relation='staff_commission_line_payment_rel',
                                             column1='payment_id', column2='commission_line_id', string='Commission Lines')
    non_commissionable = fields.Boolean('Non-Commissionable', default=False)

    