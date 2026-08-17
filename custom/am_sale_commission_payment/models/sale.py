from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    commissionable_amount = fields.Float('Commissionable Amount', help="Amount to be used for commission (tendered amount less non-commissionable vouchers)", copy=False)

    def _get_commission_base_amount(self):
        return self.commissionable_amount if self.commissionable_amount else self.tendered_amount

    @api.depends('am_line_type')
    def _compute_show_commission_line_update(self):
        super()._compute_show_commission_line_update()
        for rec in self:
            if getattr(rec, 'am_line_type', False) == 'deposit_paid':
                rec.show_commission_line_update = False


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _has_missing_commission(self):
        """
        Return True if any commissionable line is missing required staff.
        Mirrors the inclusion/assignment rules from am_sale_commission._create_commission_lines():
          - product/consu: needs at least one therapist
          - service: needs at least one consultant AND at least one therapist
        Lines with no product_id or price_subtotal <= 0 are excluded.
        """
        self.ensure_one()
        for line in self.order_line.filtered(lambda l: l.product_id and l.price_subtotal > 0 and getattr(l, 'am_line_type', False) != 'deposit_paid'):
            if line.product_id.detailed_type in ('product', 'consu'):
                if not line.therapist_1_id and not line.therapist_2_id:
                    return True
            else:
                if (not line.consultant_1_id and not line.consultant_2_id) or \
                        (not line.therapist_1_id and not line.therapist_2_id):
                    return True
        return False

    def button_payment(self):
        """
        Extend the base button_payment() to also show the pre-payment warning popup
        when any sale order line is missing commission staff — even if no discounts apply.

        - Discounts apply → super() opens the popup; show_commission_warning is computed
          on the wizard record, so both messages appear automatically if needed.
        - No discounts, commission missing → open the popup directly.
        - Neither → super() proceeds straight to the payment wizard.
        """
        self.ensure_one()
        applicable = self.get_applicable_discounts()
        if any(applicable.values()):
            return super().button_payment()
        if self._has_missing_commission():
            wiz = self.env['wiz.message.before.payment'].create({'sale_id': self.id})
            return {
                'type': 'ir.actions.act_window',
                'name': 'Confirm Payment',
                'view_mode': 'form',
                'res_model': 'wiz.message.before.payment',
                'views': [(False, 'form')],
                'target': 'new',
                'res_id': wiz.id,
                'context': {'embedded': True},
            }
        return super().button_payment()

    def _create_commission_lines(self, paid_untaxed_amount=0.0, payment_ids=None):
        super()._create_commission_lines(paid_untaxed_amount=paid_untaxed_amount, payment_ids=payment_ids)
        
        # Remove any mistakenly generated commission lines for deposits
        deposit_line_ids = self.order_line.filtered(lambda r: getattr(r, 'am_line_type', False) == 'deposit_paid').ids
        if deposit_line_ids:
            self.env['staff.commission.line'].search([('sale_line_id', 'in', deposit_line_ids)]).unlink()

    def calculate_line_commissionable_amount(self):
        """
        - This method is intended to be called after the wiz.sale.payment is confirmed
        - it assumes that there is no in-house-payment plan
        - it updates the commissionable amount for each line
        Only non-commissionable vouchers (package conversions) reduce the commission base.
        Commissionable vouchers (deposits) are excluded — staff earns commission on those.
        """
        self.ensure_one()
        tendered_line_ids = self.order_line.filtered(lambda r: r.tendered_amount > 0)
        total_tendered = sum(tendered_line_ids.mapped('tendered_amount'))

        deduction = self._non_commissionable_voucher_total()
        if total_tendered !=0:
            for line in tendered_line_ids:
                line.commissionable_amount = line.tendered_amount - deduction * line.tendered_amount / total_tendered
        else:
            for line in tendered_line_ids:
                line.commissionable_amount = 0



