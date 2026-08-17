from odoo import fields, models, _
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    interco_reclass_je_id = fields.Many2one(
        'account.move',
        string='Interco Reclass JE',
        help='Reclass journal entry in this branch (Company B) created for an interco payment. '
             'Same company as the payment, so a Many2one is safe here.',
    )

    am_source = fields.Selection(
        [('normal', 'Normal'), ('deposit', 'Deposit')],
        string='Source of fund',
        default='normal',
    )
    is_deposit_collection = fields.Boolean(
        string='Deposit Collection',
        default=False,
        help='Set when this payment is collecting a deposit from a customer. '
             'Loyalty points are not earned on deposit collection — they are earned '
             'when the deposit is applied on a sale order instead.',
    )
    sale_order_id = fields.Many2one(
        'sale.order',
        string='Sale Order',
        compute='_compute_sale_order_id',
        compute_sudo=True,
    )

    def _compute_sale_order_id(self):
        for payment in self:
            sale_orders = payment.reconciled_invoice_ids.invoice_line_ids.sale_line_ids.order_id
            payment.sale_order_id = sale_orders[:1]

    def am_payment_cancel(self):
        """
        Cancel an interco cross-branch payment.
        Locates the reclass JE (B) and interco JE (A) via interco_reclass_je_id,
        then cancels all three in order: interco JE in A → reclass JE in B → payment.
        """
        self.ensure_one()

        if not self.interco_reclass_je_id:
            raise UserError(_('This payment is not linked to an interco reclass journal entry.'))

        reclass_je = self.interco_reclass_je_id

        interco_je = self.env['account.move'].sudo().browse(reclass_je.interco_je_dest)
        if not interco_je.exists():
            raise UserError(_('Interco journal entry in the invoice branch not found.'))

        # 1. Cancel interco JE in A (unreconciles from invoice)
        if interco_je.state == 'posted':
            interco_je.button_draft()
        if interco_je.state == 'draft':
            interco_je.button_cancel()

        # 2. Cancel reclass JE in B (unreconciles from payment AR line)
        if reclass_je.state == 'posted':
            reclass_je.button_draft()
        if reclass_je.state == 'draft':
            reclass_je.button_cancel()

        # 3. Cancel this payment
        if self.state == 'posted':
            self.action_draft()
        if self.state == 'draft':
            self.action_cancel()

        # Log on each entry
        msg = _('Interco payment cancelled.')
        interco_je.message_post(body=msg)
        reclass_je.message_post(body=msg)
        self.move_id.message_post(body=msg)

    def action_draft(self):
        user = self.env.user
        # if user.has_group('base.group_system'):
        return super(AccountPayment, self).action_draft()

        # elif self and len(self) > 0:
        #     raise UserError("You are not allowed to set the payment to draft.")
