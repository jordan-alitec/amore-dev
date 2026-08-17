from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _get_outstanding(self):
        self.ensure_one()
        # invoices = self.mapped('invoice_ids')
        invoices = self.mapped('invoice_ids').filtered(lambda inv: inv.state != 'cancel')
        residual_lst = invoices.mapped('amount_residual')
        return residual_lst and sum(residual_lst) or 0.0

    def _get_amount_to_tender(self):
        """
        Return the amount to be tendered to settle the invoices (net of any package conversion)
        """
        self.ensure_one()
        to_tender_untaxed = self.amount_untaxed - self._voucher_total()
        tax_ids = self.order_line.filtered(lambda x: x.price_tax != 0).mapped('tax_id')
        tax_id = tax_ids and tax_ids[0] or False
        to_tender_taxed = tax_id and tax_id.compute_all(to_tender_untaxed)['total_included'] or to_tender_untaxed
        return to_tender_taxed
