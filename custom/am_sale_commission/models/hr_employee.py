from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    def get_targets(self, date):
        """
        Given an employee, return the targets for the requested date.
        """
        self.ensure_one()
        date  = date or fields.Date.today()

