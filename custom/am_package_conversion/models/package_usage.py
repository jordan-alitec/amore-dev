from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class PackageUsage(models.Model):
    _inherit = 'package.usage'

    def button_cancel(self):
        self.ensure_one()

        if self.package_type == 'credit':
            if self.credit_package_id.state in ['converted', 'cancelled']:
                raise UserError('This package has been converted or cancelled already. You cannot cancel the usage')
        else:
            if self.service_package_id.state in ['converted', 'cancelled']:
                raise UserError('This package has been converted or cancelled already. You cannot cancel the usage')

        super(PackageUsage, self).button_cancel()
