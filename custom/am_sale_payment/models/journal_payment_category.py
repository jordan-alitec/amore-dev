from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class JournalPaymentCategory(models.Model):
    _name = 'journal.payment.category'
    _description = 'Journal Payment Category'

    name = fields.Char(string='Name', required=True)
