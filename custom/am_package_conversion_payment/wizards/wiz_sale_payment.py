from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizSalePayment(models.TransientModel):
    _inherit = 'wiz.sale.payment'

    package_conversion_ids = fields.One2many(
        'package.conversion.simulator',
        compute='_compute_package_conversion_ids',
        string='Converted Packages',
    )

    @api.depends('sale_id')
    def _compute_package_conversion_ids(self):
        for wiz in self:
            if wiz.sale_id:
                wiz.package_conversion_ids = wiz.sale_id.package_simulator_ids
            else:
                wiz.package_conversion_ids = False

    def action_cancel(self):

        res = super(WizSalePayment, self).action_cancel()
        return res