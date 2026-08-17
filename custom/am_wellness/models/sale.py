from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    # TODO: Review if 'therapist_commission' is actually used. No business logic reads this value.
    #  Consider removing in a future version.
    am_line_type = fields.Selection(selection_add=[('therapist_commission', 'Therapist Commission')])
