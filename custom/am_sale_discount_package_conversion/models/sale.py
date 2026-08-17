from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _additional_explain_mode_msg(self):
        self.ensure_one()
        msg = super()._additional_explain_mode_msg()
        if self.used_package_conversion_count > 0:

            msg += "\n\nThis sale order has package conversion(s) applied. "
            conversion_amount_untaxed = self.total_conversion_amount
            tax_id = self.company_id.account_sale_tax_id
            if tax_id:
                conversion_amount_taxed = tax_id.compute_all(
                    conversion_amount_untaxed,
                    self.currency_id, quantity=1.0)['total_included']
            else:
                conversion_amount_taxed = conversion_amount_untaxed
            msg += f"\nPackage Conversion (after tax) = {conversion_amount_taxed:,.2f}"
            msg += f"\nAmount Payable = {self.amount_total - conversion_amount_taxed:,.2f}"
        return msg