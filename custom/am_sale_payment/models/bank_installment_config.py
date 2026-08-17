from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class BankInstallmentConfig(models.Model):
    _name = 'bank.installment.config'
    _description = 'Bank Installment Configuration'

    name = fields.Char('Name')
    rate = fields.Float('Rate (%)')