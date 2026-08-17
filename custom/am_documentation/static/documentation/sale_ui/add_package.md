# Adding Packages to a Sale Order — User Guide

> This guide covers the **PACKAGE / PRODUCT section** — adding service packages, credit packages, combo packages, and physical products to a sale order. For discounts, see [Discounts](../../discount/end_user.md).

## Overview

Packages and products are added from the **PACKAGE / PRODUCT** section in the left panel of the POS order form. The panel provides filters to narrow down the catalogue, then the matching packages appear in a table in the centre panel. Once a package is added and the order is confirmed, the system automatically creates the corresponding service or credit package records for the member.

> The PACKAGE / PRODUCT section and its catalogue are only available while the order is in **Draft** status.

---

## The Left Panel — ADD and Filters

### ADD Buttons

| Button | Action |
|---|---|
| **Package** | Populates the centre panel with packages matching the current filters (service, credit, combo) |
| **Product** | Populates the centre panel with physical retail products matching the current filters |
| **Admin Fee** | Opens a wizard to add an admin fee line directly to the order |
| **Loyalty** | Opens the loyalty redemption wizard |
| **Pay Deposit** | Adds a deposit payment line (only shown when the order has no lines yet) |

### Filters

Set filters before clicking **Package** or **Product** to narrow the results shown in the centre panel.

| Filter | Type | Description |
|---|---|---|
| **Division** | Dropdown | Restrict to a business division: Wellness, Fitness, or Personal Trainer |
| **Type** | Dropdown | Restrict by package type: Service Package, Credit Package, Session, or Combo Package |
| **Category** | Dropdown | Restrict by POS category |
| **Keyword** | Text | Search by product code or name |
| **Package** button | — | Apply filters and populate the Packages table with matching packages |
| **Product** button | — | Apply filters and populate the Packages table with matching physical products |

---

## Adding a Package (Service or Credit)

### Step 1 — Set filters (optional)

In the left panel, set the relevant filters:

- **Division** — set to `Wellness`, `Fitness`, or `Personal Trainer` to limit results
- **Type** — set to `Service Package`, `Credit Package`, `Session`, or `Combo Package`
- **Category** — further restrict by package category if needed
- **Keyword** — type part of the package name or code to search

### Step 2 — Click Package

Click the **Package** button. The **Packages** table in the centre panel refreshes to show all packages matching the current filters.

Each row in the table shows:

| Column | Description |
|---|---|
| **Code** | Product code |
| **Name** | Package name |
| **Price** | List price |
| **Loyalty** | Loyalty points awarded |
| **Qty** | Quantity to add (editable, default: 1) |
| **Birthday** | Applies a birthday promotion (shown where available) |
| **Add** | Adds the package line to the order |
| **Redeem** | Redeems the package against an existing member balance (shown where applicable) |

### Step 3 — Set quantity

Change **Qty** if the member is purchasing more than one of the same package.

### Step 4 — Click Add

Click the **Add** button on the row.

**If the package requires a branch selection** (Fitness service packages with multi-club support), a **Branch Selection** popup opens:

- Select the club(s) where the member will use the package from the **Branch(es)** field
- Click **Add** to confirm and add the line to the order
- Click **Cancel** to abort without adding

> The maximum number of clubs selectable per package is configured on the product. Selecting more than the allowed number will show an error.

If no branch selection is required, the line is added directly.

---

## Adding a Physical Product

1. Set filters if needed (Division, Category, Keyword)
2. Click **Product** — the Packages table refreshes showing physical products (storable and consumable)
3. Set the **Qty**
4. Click **Add**

---

## Package Types and What Happens on Confirmation

When **Confirm and Pay** is clicked, the system automatically creates the relevant package records:

| Package Type | Created Record | Description |
|---|---|---|
| **Service Package** | `service.package` | Sessions-based package; one record created per unit quantity |
| **Credit Package** | `credit.package` | Credit/dollar-value package; one record per unit quantity |
| **Combo Package** | `combo.package` | Combined package containing both service and credit sub-packages |
| **Session (Booking)** | — | Individual session booking |

The member can then use these packages for future service bookings and redemptions.

---

## Package Filtering Rules

The Packages table only shows packages that meet all of the following:

- The package is **available for sale** at the current branch (`sale_company_ids` includes the current branch, or is unrestricted)
- The package is **currently valid** — today falls within the package's start and end dates (packages with no dates set are always shown)
- The package matches any **Division**, **Type**, or **Category** filters set in the left panel

---

## Adjusting Quantity After Adding

Once a line is on the order, use the **+** and **−** buttons on the order line to adjust the quantity, as long as:

- The order is still in **Draft**
- No discount has been applied to that line

---

## Removing a Line

Click the **trash icon** on the order line to delete it. Lines with an active discount applied cannot be deleted — remove the discount first.

---

## Frequently Asked Questions

**Why is a package not showing in the Packages table?**
Check that the package is within its validity dates and that its `sale_company_ids` includes the current branch. Also verify that the Division, Type, or Category filters match the package's configuration.

**Why does a Branch Selection popup appear when I click Add?**
Certain Fitness service packages require specifying which club(s) the member will use. This is configured on the product. Select the appropriate branch(es) in the popup and confirm to proceed.

**Can I add the same package more than once?**
Yes. You can add the same package on separate lines, or increase the **Qty** field to add multiple units in one line.

**What happens to the packages if I cancel the order?**
Any service or credit packages created on confirmation are automatically set to **Cancelled** and their balance is zeroed. The locker rental (if any) also reverts to its previous state.

**Can I add packages after confirming the order?**
No. The ADD buttons and Packages table are only available in Draft status. To add more packages, cancel the order and reset to draft — or create a new order.
