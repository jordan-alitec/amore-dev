from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class CreditPackage(models.Model):
    _inherit = 'credit.package'

    def is_unused(self):
        """
        Return True if for all the credit.package in the self, the unamortized amount is equal to the tendered amount
        """
        lst = self and [rec.unamortized_amount == rec.tendered_amount for rec in self] or [True]
        return all(lst)


class ServicePackage(models.Model):
    _inherit = 'service.package'

    def is_unused(self):
        """
        Return True if for all the service.package in the self, the unamortized amount is equal to the tendered amount
        """
        lst = self and [rec.purchased_qty == rec.qty for rec in self] or [True]
        return all(lst)
