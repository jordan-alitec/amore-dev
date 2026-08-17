# Sale Orders — User Guide

> This guide covers the **Sale Order (POS)** interface used at Amore branches to sell packages, products, and manage member transactions. For commission management, see the Commission documentation.

## Overview

The Sale UI provides a POS-style interface for processing member transactions. The form is divided into three panels:

- **Left panel (15%)** — section navigation and contextual action buttons
- **Centre panel (55%)** — member info, package catalogue, and section-specific content
- **Right panel (30%)** — order lines and totals

Orders start in draft, are confirmed with **Confirm and Pay**, and then proceed to invoicing.

---

## Roles

| Role | Responsibilities |
|---|---|
| **Sales Staff** | Create and process sale orders, apply discounts, confirm and pay |
| **Therapist** | View assigned orders |
| **Manager / Admin** | Lock/unlock commissions, apply all discount types |

---

## Workflow Summary

```
Draft → (Confirm and Pay) → Sale/Done
      ↘ Cancelled → Reset to Draft → Draft
```

---

## Opening a Sale Order

1. Go to **Point of Sale > Orders**
2. Click **New** to create a new order, or open an existing one from the list
3. Set the member in the **Member** field — do this before adding items

---

## The Panel System

The left panel contains section navigation buttons. Click a button to switch to that section. The active section is shown **underlined and highlighted**; all other sections appear in grey.

> **PACKAGE / PRODUCT** switches automatically to **PAYMENT** when the order is confirmed.

---

### PACKAGE / PRODUCT section

Use this section to add items to the order.

**ADD buttons:**

| Button | Action |
|---|---|
| **Package** | Opens the package selection wizard (service, credit, combo packages) |
| **Product** | Opens the product selection wizard (physical retail items) |
| **Admin Fee** | Opens a wizard to add an admin fee line |
| **Loyalty** | Opens the loyalty redemption wizard |
| **Pay Deposit** | Adds a deposit payment line (only shown when no lines exist yet) |

**Filters** — set before clicking Package or Product to pre-filter the catalogue:

| Filter | Description |
|---|---|
| **Division** | Restrict by business division (Wellness, Fitness, Personal Trainer) |
| **Type** | Restrict by package type (Service, Credit, Combo, Session) |
| **Category** | Restrict by POS category |
| **Keyword** | Free-text search by product code or name |

Below the filters, the **Packages** table lists matching packages. Adjust the **Qty** field and click **Add** to add to the order. A **Birthday** promo button and a **Redeem** button appear where applicable.

> For Fitness service packages that support multi-club usage, clicking **Add** opens a **Branch Selection** popup. Select the club(s) where the member will use the package, then click **Add** to confirm, or **Cancel** to abort.

---

### PAYMENT section

> This section becomes active automatically when the order is confirmed.

Use this section to manage payment details:

- **Apply Deposit** — applies an existing member deposit to this order (shown when a claimable deposit exists)
- **Applied Deposits** — displays any deposits already applied (read-only tags)
- **In-House Payment** — toggle on to enable in-house payment processing
- **IHP** — select the internal payment account when in-house payment is active

**Technical fields** (visible to managers):

| Field | Description |
|---|---|
| **Stop Add Package** | Prevents adding further packages to this order |
| **Discount Unallocated** | Remaining discount not yet applied to lines |
| **Item / Category / Order Discount Lock** | Locks specific discount types from further changes |

---

### LOCKER section

Displays locker rental information linked to this member's order. All fields are read-only.

| Field | Description |
|---|---|
| **Locker Branch** | The branch where the locker is assigned |
| **Old Expiry Date** | Previous locker contract end date |
| **New Expiry Date** | New locker contract end date after renewal |
| **Old Rental Partner** | Previous locker holder (if transferred) |

---

### CONVERSION section

Use this section when a member is converting package benefits.

1. Toggle **Use Conversion** on to enable conversion mode
2. Click **Member Package** to select the package to convert from
3. Review the simulated conversion in the **Package Simulator** table (read-only)
4. Use the action buttons:
   - **Convert** — applies the conversion
   - **Reverse** — undoes the last conversion
   - **Apply** — finalises the conversion and adds lines to the order

Conversion summary totals are displayed below the simulator table.

---

## Centre Panel — Member Info

The centre panel always shows member information at the top:

| Field | Description |
|---|---|
| **Member** | The customer for this order |
| **Loyalty Points** | Current redeemable loyalty balance |
| **Expiring Points** | Points expiring soon |
| **Explain** | Toggle to show detailed pricing breakdown in the order lines (visible after confirmation) |

---

## Reading the Order Lines

The right panel shows the **Items** tab with all order lines.

Each line displays:

```
Qty x (Code) - Product Name
     Unit Price: $ Amount
```

Section rows (package headers) appear with a **grey background** to visually group their lines.

**Line actions:**

| Button | Action |
|---|---|
| **+** | Increase quantity by 1 |
| **−** | Decrease quantity by 1 |
| **Delete** | Remove the line (draft orders only) |
| **Remove** | Remove an applied order or category discount from the line |
| **Explain** | Show the discount breakdown for this line (visible in Explain mode) |

Totals and taxes are shown at the bottom of the order lines area.

---

## Discounts

Three discount types can be applied from the header buttons, subject to availability and lock status:

| Button | Scope |
|---|---|
| **Item Discount** | Applies a discount to a specific selected line |
| **Category Discount** | Applies a discount to all lines in a given category |
| **Order Discount** | Applies a discount across the entire order |

> These buttons are only visible when the order is in an editable state and the corresponding discount type has not been locked.

---

## Commission Lock / Unlock

The **Commission Lock** and **Commission Unlock** header buttons control whether commissions on this order can be modified.

- Click **Commission Lock** to freeze commission values — use this once the order is finalised
- Click **Commission Unlock** to allow further commission edits

> The **Commission** tab (visible to system administrators) shows the full per-line commission breakdown and allows manual updates via the **Update Commission Lines** button.

---

## Confirm and Pay

Once all items and discounts are set:

1. Click **Confirm and Pay** (visible in Draft and Sent states)
2. The order moves from **Draft → Sale**
3. The **PAYMENT** section becomes active automatically

---

## Cancel / Reset to Draft

- **Cancel** — available in most states; moves the order to **Cancelled**
- **Reset to Draft** — available when the order is **Cancelled**; returns it to **Draft** so it can be edited and resubmitted

---

## Status Reference

| Status | Meaning |
|---|---|
| **Draft** | Order created, not yet confirmed |
| **Sent** | Order sent for review (quotation stage) |
| **Sale** | Order confirmed and active |
| **Done** | Order fully completed |
| **Cancelled** | Order was cancelled |

---

## Navigation

| Menu | Description |
|---|---|
| **Point of Sale > Orders** | Main list of all sale orders |
| **Point of Sale > Session Closing** | Close the current sales session (managers only) |
| **Point of Sale > Commission** | Staff commission lines (managers only) |

---

## Frequently Asked Questions

**Why are some panel buttons greyed out?**
All section buttons are always visible. The active section is underlined; inactive sections appear in muted grey. There is no hidden state.

**Why are the discount buttons greyed out or hidden?**
Discount buttons are hidden if the order is not in draft, already cancelled, or if the corresponding discount type has been locked.

**Can I add items after confirming?**
No. The ADD buttons and Package catalogue are only accessible in the PACKAGE / PRODUCT section, which requires the order to be in Draft. Cancel and reset to draft if changes are needed.

**What is the Branch Selection popup?**
For certain Fitness service packages, the system requires you to specify which club(s) the member will use. Clicking **Add** on such a package opens a small popup where you select the branch(es). Confirm to add the line, or Cancel to abort.

**What does "In-House Payment" mean?**
In-house payment routes the transaction through an internal payment account instead of a standard payment gateway. Select the appropriate **IHP** account when enabled.

**Can I undo a package conversion?**
Yes. Use the **Reverse** button in the Conversion section before clicking **Apply**. Once applied and confirmed, contact a manager to reverse manually.
