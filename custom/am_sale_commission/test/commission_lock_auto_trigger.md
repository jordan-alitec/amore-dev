# Test Cases — Auto Commission Lock on Full Payment

**Feature:** When a customer invoice is fully paid via a real `account.payment`, the linked
sale order's `commission_locked` flag should be set automatically.  
**Module:** `am_sale_commission`  
**File:** `models/account_move.py` — `_compute_payment_state` override  

---

## TC-01 — Full payment via Sale Order wizard locks commission

**Path:** Sale Order → Confirm & Pay button → `wiz.sale.payment`

**Preconditions:**
- A sale order exists in `draft` state with at least one service line and assigned consultants/therapists
- `commission_locked` is `False`

**Steps:**
1. Open the sale order
2. Click **Confirm & Pay**
3. Enter payment lines that cover the full amount (`remaining_amount == 0`)
4. Click **Pay**

**Expected:**
- Invoice is created and posted
- Payment(s) are created and posted
- Invoice and payment are reconciled → `payment_state = 'paid'`
- `sale.order.commission_locked` becomes `True`
- `staff.commission.line` records are created for the eligible sale lines

---

## TC-02 — Full payment via Invoice multi-payment wizard locks commission

**Path:** Posted Invoice → Register Multiple Payments button → `wiz.invoice.payment`

**Preconditions:**
- A confirmed sale order has a posted invoice with `payment_state = 'not_paid'`
- `commission_locked` is `False`

**Steps:**
1. Open the invoice linked to the sale order
2. Click **Register Multiple Payments**
3. Enter payment lines covering the full `amount_residual`
4. Click **Pay**

**Expected:**
- Payment(s) are created and posted
- Invoice is reconciled → `payment_state = 'paid'`
- `sale.order.commission_locked` becomes `True`
- `staff.commission.line` records are created

---

## TC-03 — Partial payment does NOT lock commission

**Path:** Invoice → `wiz.invoice.payment` with amount less than full balance

**Preconditions:**
- A confirmed sale order has a posted invoice with `payment_state = 'not_paid'`
- `commission_locked` is `False`

**Steps:**
1. Open the invoice
2. Click **Register Multiple Payments**
3. Enter payment lines covering only part of the amount (e.g. 50% of balance)
4. Click **Pay**

**Expected:**
- Invoice `payment_state` becomes `'partial'`, not `'paid'`
- `commission_locked` remains `False`
- No `staff.commission.line` records are created

---

## TC-04 — Interco payment does NOT lock commission

**Path:** Unpaid Invoices wizard → `wiz.other.branch.pay`

**Preconditions:**
- A confirmed sale order in Branch A has a posted invoice
- The payment is registered from Branch B (cross-branch)
- `commission_locked` is `False` on Branch A's sale order

**Steps:**
1. Open the Unpaid Invoices wizard from Branch B
2. Select the invoice from Branch A
3. Select a journal and confirm the interco payment

**Expected:**
- A payment is created in Branch B
- Two journal entries are created (reclass in Branch B, interco in Branch A)
- Branch A's invoice is reconciled via the interco JE → `payment_state = 'paid'`
- **`commission_locked` remains `False`** on the sale order (no `account.payment` reconciled directly against Branch A's invoice)
- No `staff.commission.line` records are created by the auto-lock

---

## TC-05 — Already-locked order is not double-locked

**Path:** Any payment path on an order already locked

**Preconditions:**
- A sale order has `commission_locked = True` (locked manually or by a prior payment)
- A second payment is registered against a remaining invoice on the same order

**Steps:**
1. Register a payment that fully pays a remaining invoice on the order

**Expected:**
- `_compute_payment_state` fires
- The `filtered(lambda o: not o.commission_locked)` guard skips the already-locked order
- No duplicate `staff.commission.line` records are created
- No error is raised

---

## TC-06 — Payment via manual journal entry does NOT lock commission

**Path:** Manual reconciliation via journal entry (no `account.payment` involved)

**Preconditions:**
- A posted invoice with `payment_state = 'not_paid'`
- `commission_locked` is `False`

**Steps:**
1. Create a manual journal entry that debits the bank account and credits the customer AR account for the full invoice amount
2. Post the JE
3. Manually reconcile the JE's AR line with the invoice's AR line

**Expected:**
- Invoice `payment_state` becomes `'paid'`
- `_has_real_payment()` returns `False` (no `account.payment` linked to any reconcile record)
- `commission_locked` remains `False`

---

## TC-07 — Split payment across two journals locks commission once fully paid

**Path:** Sale Order → Confirm & Pay → two payment lines (e.g. Cash + Card)

**Preconditions:**
- A sale order with total amount requiring two payment journals
- `commission_locked` is `False`

**Steps:**
1. Open the sale order and click **Confirm & Pay**
2. Add two payment lines (e.g. $500 Cash + $500 Card) that together cover the full amount
3. Click **Pay**

**Expected:**
- Two `account.payment` records are created and posted
- Invoice is reconciled against both payments → `payment_state = 'paid'`
- `commission_locked` becomes `True` exactly once
- `staff.commission.line` records reflect the correct payment split

---

## TC-08 — Commission lock fires only once even if payment_state recomputes multiple times

**Scenario:** Odoo may recompute `_compute_payment_state` multiple times in one transaction
(e.g. when posting multiple payments in a loop).

**Expected:**
- The `prev.get(move.id) == 'paid'` guard ensures the lock is only triggered on the
  first transition from non-paid → paid
- Subsequent recompute calls for the same already-`paid` invoice are no-ops
- No duplicate commission lines are created

---

## Edge Cases to Verify Manually

| Scenario | Expected `commission_locked` |
|---|---|
| Invoice cancelled after payment and re-paid | `True` after second full payment |
| Sale order with zero-amount lines only | `False` — `button_commission_lock` guards against zero total |
| Invoice linked to multiple sale orders | All linked sale orders are locked |
| Sale order with no invoice lines mapped to `sale_line_ids` | No orders found via `line_ids.sale_line_ids.order_id` — no lock, no error |
