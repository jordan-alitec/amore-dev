from odoo import api, fields, models, _
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = "account.move"

    @api.depends('move_type', 'line_ids.amount_residual')
    def _compute_payments_widget_reconciled_info(self):
        super()._compute_payments_widget_reconciled_info()
        invoices = self.filtered(lambda m: m.move_type == 'out_invoice' and m.state == 'posted')
        if not invoices:
            return
        order_ids = invoices.mapped('line_ids.sale_line_ids.order_id')

        order_ids.compute_commission_amount_paid()

    def action_cancel_payments(self):
        self.ensure_one()
        payment_ids = self._get_reconciled_payments()

        related_commission_line_ids = payment_ids.mapped('commission_line_ids')
        payment_related_to_commission_ids = related_commission_line_ids.mapped('payment_ids')
        odd_payment_ids = payment_related_to_commission_ids - payment_ids
        if odd_payment_ids:
            raise UserError('These payments %s should be cancelled first' % (odd_payment_ids.mapped('name')))

        related_commission_line_ids.unlink()
        res = super().action_cancel_payments()
        return res
