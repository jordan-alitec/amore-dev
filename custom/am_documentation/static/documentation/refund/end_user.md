# Refunds — User Guide

## Overview

The refund process allows a system administrator to close a member's service or credit package and record the refund details for audit purposes.

- **Service package** — the remaining session quantity is recorded and the package is zeroed
- **Credit package** — the refundable amount is calculated based on how much of the tendered amount has already been consumed at catalogue rates; the package is then zeroed

Refunds can be cancelled to fully restore the package to its state before the refund was processed.

Individual usage records can also be cancelled separately, reversing the qty or amount consumed by a single session or transaction, without closing the package.

---

## Roles

| Role | Responsibilities |
|---|---|
| **System Admin** | Process refunds, cancel refunds, cancel usage records |

> Refund buttons are only visible to **System Administrators**. Regular staff and managers cannot see or trigger refunds.

---

## Refunding a Service Package

A service package refund records the remaining session quantity and sets it to zero.

1. Open the member's **Service Package** record
2. Click **Refund** in the header
3. The system immediately:
   - Saves the current **Qty** in the **Refund Qty** field
   - Sets the remaining **Qty** to `0`
   - Records the **Refund Date** (today)
   - Saves the package state before refund in **Status Before Refund**
   - Moves the package state to **Done**

> The **Refund** button is only visible when the package has not already been refunded.

---

## Refunding a Credit Package

A credit package refund computes the refundable amount and zeroes the remaining credit.

1. Open the member's **Credit Package** record
2. Click **Refund** in the header
3. The system immediately:
   - Calculates the **Refund Amount** (see calculation below)
   - Saves the current credit balance in **Credit Before Refund**
   - Sets the remaining **Amount** to `0.00`
   - Records the **Refund Date** (today)
   - Saves the package state before refund in **Status Before Refund**
   - Moves the package state to **Done**

> The **Refund** button is only visible when the package has not already been refunded.

### Refund Amount Calculation

The refund amount is not the remaining credit balance. It is calculated by reconstructing how much of the **tendered amount** (what the member actually paid) has already been consumed, valuing each used session at the **catalogue rate** — without any member discount:

```
used_at_catalogue = Σ (activity catalogue price × qty)  for all sessions in state "used"
refund_amount     = max(0, tendered_amount − used_at_catalogue)
```

**Why catalogue price?**
A member who purchased a discounted package cannot carry the discount benefit into a refund. Sessions already consumed are valued at the standard catalogue rate, which may result in a refund amount lower than the remaining credit balance.

**Example:**

| | |
|---|---|
| Amount paid (tendered) | 800 |
| Original credit (with 20% discount) | 1,000 |
| Remaining credit balance | 400 |
| Sessions used — catalogue value | 600 |
| **Refund amount** | **max(0, 800 − 600) = 200** |

The member has 400 remaining credit but receives only 200 as a refund, because 600 worth of sessions were consumed at catalogue rates.

If the sessions consumed at catalogue rates exceed or equal the tendered amount, the refund amount is **zero**.

---

## Cancelling a Refund

A refund can be reversed if it was processed in error. This fully restores the package to its state before the refund.

1. Open the refunded **Service Package** or **Credit Package** record
2. Click **Cancel Refund** in the header
3. The system restores:
   - The original **Qty** (service packages) from the **Refund Qty** field
   - The original credit balance (credit packages) from the **Credit Before Refund** field
   - The **State** to what it was before the refund
   - Clears all refund fields: **Refund Date**, **Refund Amount** / **Refund Qty**, **Credit Before Refund**, and **Status Before Refund**

> The **Cancel Refund** button is only visible when the package is currently in a refunded state.

---

## Cancelling a Usage Record

Individual usage records can be cancelled to reverse a specific session or transaction without refunding the entire package.

1. Open the **Package Usage** record to cancel
2. Click **Cancel** on the usage line
3. The system reverses the qty or amount deducted from the linked package and marks the usage as **Cancelled**

> Cancelling a usage record adds the consumed qty or amount back to the package. It does not affect the package's refunded status.

---

## Viewing Refund Details

Refund information is stored on the **Administration** tab of the package form and is only visible once the package has been refunded:

| Field | Package Type | Description |
|---|---|---|
| **Refund Date** | Both | Date the refund was processed |
| **Refund Qty** | Service | Session quantity at the time of refund |
| **Refund Amount** | Credit | Computed refundable amount (tendered amount minus catalogue-priced usage) |
| **Credit Before Refund** | Credit | Actual remaining credit balance at the time of refund — stored to restore the package if the refund is cancelled |
| **Status Before Refund** | Both | Package state immediately before the refund was applied |

---

## Status Reference

| State | Meaning |
|---|---|
| **New** | Package created, not yet validated |
| **Valid** | Package is active and available for use |
| **Expired** | Package has passed its expiry date |
| **Extended** | Package expiry has been extended |
| **Done** | Package is fully consumed or refunded |
| **Cancelled** | Package was cancelled |

> A refunded package is moved to **Done** state. The **Refund Date** field confirms whether Done was reached via refund or normal consumption.

---

## Button Visibility Reference

| Button | Visible when |
|---|---|
| **Refund** | Package has not been refunded — System Admin only |
| **Cancel Refund** | Package has been refunded — System Admin only |

---

## Frequently Asked Questions

**Can a package be refunded more than once?**
No. Once a package is refunded, the **Refund** button is hidden. Use **Cancel Refund** first to reverse the refund before taking any further action.

**Why is the refund amount for a credit package lower than the remaining credit balance?**
The refund is calculated on the **tendered amount** (what was paid), not the credit balance. Sessions already consumed are valued at catalogue rates — without the discount applied when the package was purchased. This means a discounted package may show a lower refund than the remaining balance implies.

**Can a refunded package be reactivated for use?**
Yes, by clicking **Cancel Refund**. This fully restores the original qty or credit balance and returns the package to its previous state.

**Does refunding a package affect the member's invoice?**
No. Refunding a package zeroes the balance and closes it, but does not modify the original invoice or automatically issue a credit note. Any financial adjustment to the invoice must be handled separately in accounting.

**Who can process a refund?**
Only System Administrators. The Refund and Cancel Refund buttons are hidden for all other user groups.

**What is the difference between cancelling a usage record and refunding a package?**
Cancelling a usage record reverses a single session or transaction — the package remains active and the reversed qty or amount is returned to it. Refunding a package zeroes the entire remaining balance and closes the package.

**What if the member's sessions at catalogue price already exceed what they paid?**
The refund amount is capped at zero — it cannot be negative. In this case there is nothing to refund.
