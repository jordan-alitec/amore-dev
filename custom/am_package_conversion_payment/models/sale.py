from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)

DEFAULT_CONVERT_MIN = 500

class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _non_commissionable_voucher_total(self):
        """Package conversions (top-up and normal) — customer draws down pre-paid credit."""
        self.ensure_one()
        return (super()._non_commissionable_voucher_total()
                + self.applied_service_converted_amount
                + self.applied_credit_converted_amount)



    def _get_conversion_amount_taxed(self):
        """
        Return the total package conversion amount including tax for this sale order.
        """
        self.ensure_one()
        conversion_amount = getattr(self, 'applied_service_converted_amount', 0.0) + getattr(self, 'applied_credit_converted_amount', 0.0)

        if not conversion_amount:
            return 0.0

        tax_ids = self.order_line.mapped('tax_id')
        tax_id = tax_ids[:1]
        if tax_id:
            tax_res = tax_id.compute_all(conversion_amount)
            return tax_res['total_included']
        return conversion_amount

    def _create_invoices(self, grouped=False, final=False, date=None):
        """
        Normal (non-IHP) flow.
        - Set conversion_amount_taxed on the invoices.
        - Adjust amount_payable_this_invoice: total - conversion.
        """
        invoices = super()._create_invoices(grouped=grouped, final=final, date=date)
        conversion_amount_taxed = self._get_conversion_amount_taxed()
        if conversion_amount_taxed:
            tax_id = self.order_line.mapped('tax_id')[:1]
            rate = tax_id.amount if tax_id else 0.0
            for invoice in invoices:
                invoice.conversion_amount_taxed = conversion_amount_taxed
                invoice.amount_payable_this_invoice = invoice.amount_total - conversion_amount_taxed
                payable_taxed = invoice.amount_total - conversion_amount_taxed
                if rate:
                    invoice.amount_payable_untaxed_this_invoice = payable_taxed * 100.0 / (100.0 + rate)
                else:
                    invoice.amount_payable_untaxed_this_invoice = payable_taxed
        return invoices

    def _create_multiple_down_payment(self):
        """
        IHP flow.
        - Set conversion_amount_taxed on the first invoice.
        - If conversion: amount_payable_this_invoice = 0 on the first invoice (logic to be refined later).
        """
        action = super(SaleOrder, self)._create_multiple_down_payment()
        conversion_amount_taxed = self._get_conversion_amount_taxed()
        if conversion_amount_taxed and action.get('res_id'):
            first_invoice_id = self.env['account.move'].browse(action['res_id'])
            first_invoice_id.conversion_amount_taxed = conversion_amount_taxed
            first_invoice_id.amount_payable_this_invoice = first_invoice_id.amount_total - conversion_amount_taxed
            tax_id = self.order_line.mapped('tax_id')[:1]
            rate = tax_id.amount if tax_id else 0.0
            payable_taxed = first_invoice_id.amount_total - conversion_amount_taxed
            if rate:
                first_invoice_id.amount_payable_untaxed_this_invoice = payable_taxed * 100.0 / (100.0 + rate)
            else:
                first_invoice_id.amount_payable_untaxed_this_invoice = payable_taxed

            # Re-generate the payment schedule narration now that amount_payable_this_invoice is correct
            ihp_invoice_ids = self.invoice_ids.filtered(
                lambda i: i.state == 'posted' and i.move_type == 'out_invoice'
            )
            msg = self.update_invoice_payment_info(ihp_invoice_ids)
            ihp_invoice_ids.write({'narration': msg})

        return action

    def _prepare_voucher_wiz_vals(self):
        """
        Add the package conversion as (voucher) lines in the payment wizard
        """
        self.ensure_one()
        res = super(SaleOrder, self)._prepare_voucher_wiz_vals()

        taxed_amount = self._get_conversion_amount_taxed()
        if not taxed_amount:
            return res

        line_vals = [(0, 0, {
            'journal_id': self.company_id.voucher_journal_id.id,
            'amount': taxed_amount,
            'ref': 'Package Conversion',
            'non_commissionable': True,
            'am_source': 'package_conversion',
        })]

        res.extend(line_vals)
        return res

    def action_select_member_package(self):
        """
        After the base wizard is built, remove any package lines that were
        purchased under an IHP that is not yet fully paid — they should not
        be available for conversion until all instalments are settled.
        """
        action = super().action_select_member_package()
        wiz = self.env['wiz.select.member.package'].browse(action.get('res_id'))
        if not wiz:
            return action

        to_remove = self.env['wiz.select.member.package.line']
        for line in wiz.line_ids:
            pkg = line.credit_package_id or line.service_package_id
            if not pkg:
                continue
            sale = pkg.sale_id
            if sale and sale.ihp_id and sale.invoice_remaining_amount > 0:
                to_remove |= line

        if to_remove:
            to_remove.unlink()

        return action

    def _get_conversion_unapplied_amount(self):
        """
        Compute the unapplied conversion amount without performing the actual conversion.

        - Top-up: compared directly against service line total to avoid the discount-line
          side effect inside check_for_top_up_conversion().
        - Normal: delegates to check_for_normal_conversion() which only writes float
          fields (no irreversible side effects).

        Returns 0.0 if there are no simulators or everything is fully absorbed.
        """
        self.ensure_one()
        if not self.package_simulator_ids:
            return 0.0

        top_up_ids = self.package_simulator_ids.filtered(lambda r: r.is_top_up)
        if top_up_ids:
            service_total = sum(
                self.order_line.filtered(lambda l: l.product_id.am_type == 'service')
                .mapped('price_subtotal')
            )
            converted = top_up_ids[0].converted_amount
            return max(0.0, converted - service_total)

        # Normal conversion: run the check (writes harmless float fields only)
        self.check_for_normal_conversion()
        return (self.unapplied_credit_converted_amount or 0.0) + (self.unapplied_service_converted_amount or 0.0)

    def payment_processing(self):
        self.ensure_one()
        skip_warning = self.env.context.get('skip_conversion_warning', False)

        if self.package_simulator_ids and not skip_warning:
            unapplied = self._get_conversion_unapplied_amount()
            if unapplied > 0:
                wiz = self.env['wiz.conversion.utilization.warning'].create({
                    'sale_id': self.id,
                    'unapplied_amount': unapplied,
                })
                return {
                    'type': 'ir.actions.act_window',
                    'name': 'Package Conversion Warning',
                    'view_mode': 'form',
                    'res_model': 'wiz.conversion.utilization.warning',
                    'views': [(False, 'form')],
                    'target': 'new',
                    'res_id': wiz.id,
                }

        if self.package_simulator_ids:
            self.action_convert_package()
            self.action_check_conversion_valid()
        return super(SaleOrder, self).payment_processing()
