# Deposits — User Guide

> This guide covers how to record and apply member deposits on sale orders. For payment processing, see the [Sale Orders guide](../sale_ui/end_user.md).

## Overview

A deposit is a partial upfront payment collected from a member before their sale order is fully paid. Deposits are recorded on a draft sale order and tracked against the member's account. Once a deposit exists, it can be applied to a sale order as a voucher — reducing the amount due when the order is processed for payment.

---

## Roles

| Role | Responsibilities |
|---|---|
| **Sales Staff** | Record deposits on draft orders, apply deposits to orders |
| **Manager / Admin** | View all deposits, access Customer Deposits list, manage deposit states |

---

## Workflow Summary

```
Record a deposit:
  Draft order → (Pay Deposit) → deposit line added → (Confirm and Pay) → Deposit created (New)

Apply a deposit:
  Payment tab → (Apply Deposit) → select deposit → Deposit claimed → included in payment wizard
```

---

## Recording a Deposit

A deposit is recorded directly on a draft sale order before the order is confirmed.

1. Open the sale order in **Draft** status
2. Click **Pay Deposit** in the order header
3. The Pay Deposit wizard opens — enter the **Deposit Amount**
4. Click **Confirm**

The system adds a deposit line to the order. When **Confirm and Pay** is later clicked, the system automatically creates a deposit record in the member's account with state **New**.

> **Pay Deposit** is only visible when the order is in **Draft** status.

> A deposit product must be configured in system settings (**Settings > Amore Misc > Deposit Product**) before deposits can be recorded. If it is missing, the system will show an error.

---

## Applying a Deposit to an Order

When a member has an existing deposit (state: **New**), it can be applied to a sale order to reduce the amount due at payment.

1. Open the sale order and switch to the **Payment** tab in the left panel
2. If the member has an unclaimed deposit, the **Apply Deposit** button is visible — click it
3. The Apply Deposit wizard opens, showing only deposits belonging to the member that are in **New** state and not yet applied to another order
4. Select the deposit you want to apply
5. Click **Apply**

The deposit state changes to **Claimed** and it appears in the **Applied Deposits** field in the Payment tab. Its amount will be pre-filled as a voucher line when **Confirm and Pay** is clicked.

> **Apply Deposit** is only visible when the member has at least one unclaimed deposit. If the button is not visible, the member has no deposits available.

> Only one deposit can be selected per application. Repeat the process to apply additional deposits if the member has more than one.

---

## Payment Processing with Deposits

When an order has one or more claimed deposits, the payment wizard accounts for them automatically.

1. Click **Confirm and Pay**
2. The payment wizard opens — claimed deposit amounts appear as pre-filled voucher lines
3. Add any remaining payment methods to cover the outstanding balance
4. Click **Pay** to complete the transaction

The system creates payment entries for each line, including the voucher lines, and reconciles them against the invoice.

> The deposit voucher amount reduces the **Remaining Amount** shown in the payment wizard. Staff only need to cover the difference using cash, card, or other payment methods.

---

## Cancelling an Order with Deposits

| Scenario | What happens to the deposit |
|---|---|
| Order with a recorded deposit (not yet applied elsewhere) is cancelled | Deposit is marked **Cancelled** |
| Order where a deposit has been applied (claimed) is cancelled | Deposit reverts to **New** and becomes available to apply again |

---

## Viewing Deposits

### From the member's profile

Open the member's contact record. A **Deposits** smart button appears in the top button bar when the member has unclaimed (**New**) deposits. Click it to see the list.

### From the System Admin menu

Go to **System Admin > Customer Deposits** to view all deposits across all members. This list shows the date, member, amount, and current state of every deposit record.

> Access to the Customer Deposits menu is restricted to managers and system administrators.

---

## Status Reference

| Status | Meaning |
|---|---|
| **New** | Deposit recorded and available to apply |
| **Claimed** | Deposit has been applied to a sale order and will be used in payment |
| **Cancelled** | Deposit was cancelled (usually because the originating order was cancelled) |
| **Refunded** | Deposit amount was returned to the member |
| **Forfeited** | Deposit was forfeited and will not be refunded or applied |

---

## Button Visibility Reference

| Button | Location | Visible when |
|---|---|---|
| **Pay Deposit** | Sale order header | Order is in **Draft** status |
| **Apply Deposit** | Payment tab (left panel) | Member has at least one deposit in **New** state with no order applied |
| **Deposits** (smart button) | Member contact form | Member has at least one **New** (unclaimed) deposit |

---

## Frequently Asked Questions

**The Pay Deposit button is not visible — why?**
The button only appears when the order is in **Draft** status. If the order has already been confirmed, the button is hidden. Reset the order to Draft if needed.

**The Apply Deposit button is not visible — why?**
The member has no deposits in **New** state. Either no deposit has been recorded for them, or all existing deposits have already been claimed, cancelled, or refunded.

**Can I apply a deposit to the same order it was recorded on?**
Yes. Record the deposit with **Pay Deposit**, confirm the order, then open a new order for the same member and apply the deposit there — or it can be used on any future order for that member.

**What happens to a claimed deposit if I cancel the order?**
The deposit reverts to **New** and becomes available to apply to another order.

**Can I apply more than one deposit to a single order?**
Yes. Use **Apply Deposit** once for each deposit. Each application claims one deposit at a time.

**Who can refund or forfeit a deposit?**
State changes to **Refunded** or **Forfeited** must be done by a manager or system administrator directly on the deposit record in **System Admin > Customer Deposits**.
