from odoo import models


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _compute_payment_state(self):
        """
        After recomputing payment_state, auto-lock commission on sale orders whose
        invoice just became fully paid via a real payment (not an interco JE).

        Interco invoices are reconciled against a journal entry (account.move),
        not an account.payment, so _has_real_payment() returns False for them
        and the lock is skipped.
        """
        prev = {m.id: m.payment_state for m in self}
        super()._compute_payment_state()

        for move in self.filtered(lambda m: m.move_type == 'out_invoice' and m.payment_state == 'paid'):
            if prev.get(move.id) == 'paid':
                continue  # already was paid before — no transition to handle

            if not move._has_real_payment():
                continue  # interco: reconciled via JE, not account.payment — skip

            orders = move.mapped('line_ids.sale_line_ids.order_id')
            orders.filtered(lambda o: not o.commission_locked).with_context(
                skip_commission_access_check=True
            ).button_commission_lock()

    def _has_real_payment(self):
        """
        Return True if at least one account.payment is reconciled against this move.
        Returns False for interco invoices, which are settled via journal entries only.
        """
        self.ensure_one()
        for line in self.line_ids:
            for rec in line.matched_debit_ids + line.matched_credit_ids:
                if rec.debit_move_id.payment_id or rec.credit_move_id.payment_id:
                    return True
        return False
