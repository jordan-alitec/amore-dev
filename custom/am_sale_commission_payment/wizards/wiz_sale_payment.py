from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizSalePayment(models.TransientModel):
    _inherit = 'wiz.sale.payment'

    def action_confirm(self):
        action = super(WizSalePayment, self).action_confirm()
        self.sale_id.calculate_line_commissionable_amount()
        return action