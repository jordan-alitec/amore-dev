# Locker Management — User Guide

## Overview

The Locker Management module allows Amore branches to assign, renew, and transfer locker rentals for members. Each locker belongs to a branch configuration and tracks the assigned member, rental expiry date, and availability status. Rental transactions are processed through sale orders, keeping locker history fully traceable.

---

## Roles

| Role | Responsibilities |
|---|---|
| **Sales Staff** | View locker status from member profile, initiate rentals |
| **Branch Manager** | Assign/remove members, update expiry dates, block lockers, transfer lockers between slots |
| **Administrator** | Configure locker layouts and lock configurations |

---

## Locker States

| State | Colour | Meaning |
|---|---|---|
| **Available** | Green | No member assigned |
| **Occupied** | Blue | Member assigned and rental is active |
| **Expired** | Red | Member assigned but rental expiry date has passed |
| **Blocked** | Black | Locker is manually blocked and cannot be rented |

---

## Viewing Lockers from a Member Profile

From the member's form (**res.partner**), the **Show Locker** button gives quick access to all lockers assigned to that member.

- The button appears **blue** when all lockers are active (expiry more than 30 days away)
- The button turns **red** when at least one locker is expiring within 30 days or has already expired

Click **Show Locker** to open the list of lockers linked to the member.

---

## Locker Configuration (Branch Grid)

Administrators set up lockers per branch under **Configuration > Locker Configuration**.

### Setting up a new locker layout

1. Go to **Configuration > Locker Configuration**
2. Click **New**
3. Set the **Company** (branch)
4. Enter the number of **Rows** and **Columns** for the grid
5. Click **Create Lockers** — the system generates one locker per grid cell, named `R{row}C{column}`
6. Toggle **Locked** on to prevent further configuration changes

> Once **Locked** is enabled, only administrators can unlock it. Rows and columns become read-only.

The **Locker View** tab shows an interactive grid of all lockers with colour-coded states.

The **Lockers** tab (Branch Managers only) shows the full editable list with member assignment, expiry date, and block status per locker.

---

## Renting a Locker

Locker rentals are created through a wizard and result in a sale order.

### From the Locker Grid

1. Click on a locker cell in the grid to open it
2. In the locker form, click **Renew Rental**
3. In the wizard:
   - **Locker** — pre-filled with the selected locker
   - **Member** — select the member to assign
   - **Qty (Months)** — enter the number of months for the rental
4. Click **Confirm**

The system creates a sale order with the locker rental product and sets:
- **New Expiry Date** — calculated from the current expiry (or today for new rentals) plus the number of months
- **Previous Expiry Date** — the expiry date before this renewal
- **Previous Rental Member** — the member previously assigned (if any)

> Once the sale order is **confirmed**, the locker is automatically updated with the new member and expiry date. If the sale order is **cancelled**, the locker reverts to its previous member and expiry date.

---

## Updating a Locker Directly

Branch Managers can update a locker without going through a sale order.

1. Open the locker (from the grid or the Lockers list tab)
2. Click on a locker cell to open the **Update Member Locker** popup

> If the locker belongs to a different branch than your currently active company, the popup will not open. A warning is displayed instead: **"Not authorised to modify this locker (wrong branch)"**. Switch to the correct branch to proceed.

3. In the popup:
   - **Member** — change the assigned member (editable for Branch Managers, or if the locker is currently empty)
   - **Expiry Date** — set or update the rental end date
   - **Blocked** — toggle to block the locker from being rented (Branch Managers only)
   - **Note** — add a note that will be logged in the locker's history (appears when data has changed)
4. Use the action buttons:
   - **Update** — saves the member, expiry date, and note to the locker; available when at least one field has changed
   - **Rental** — opens the Renew Rental wizard; available when a member is selected and no other changes are pending. On an empty locker, selecting a member immediately reveals this button without needing to save first
   - **Transfer to Another Locker** — moves the member to a different locker slot; available when a member is assigned and no unsaved changes are pending
5. Click **Cancel** to close without saving

---

## Transferring a Member to Another Locker

Use the **Transfer to Another Locker** action when a member needs to move to a different locker slot within the same branch.

1. Open the locker and click **Transfer to Another Locker** in the Update popup
2. In the transfer wizard:
   - **Current Locker** and **Member** are pre-filled (read-only)
   - **New Locker** — select an available locker in the same configuration
3. Click **Transfer**

The system:
- Moves the member and expiry date to the new locker
- Clears the original locker (no member, no expiry)
- Logs a message on both lockers recording the transfer

> Only **available** (unoccupied, unblocked) lockers within the same branch configuration can be selected as the destination.

---

## Locker History

Each locker keeps a message log of all changes:
- Rental renewals (with old and new expiry dates and the related sale order)
- Rental reversals on cancellation
- Manual member updates and notes
- Transfers to/from other lockers

The log is visible in the **chatter** section at the bottom of the locker form.

---

## Locker Rental on a Sale Order

When a sale order is a locker rental, the **Locker** tab appears in the left panel of the POS order form. It is hidden on orders that have no locker linked.

| Field | Description |
|---|---|
| **Locker Branch** | The locker being rented |
| **Previous Expiry Date** | Expiry date before this order |
| **New Expiry Date** | Expiry date after confirming this order |
| **Previous Rental Member** | Member previously assigned to the locker |

All fields are read-only. The locker is updated automatically when the order is confirmed or cancelled.

---

## Frequently Asked Questions

**Can I rent a blocked locker?**
No. Blocked lockers cannot be rented. A Branch Manager must unblock the locker first.

**What happens if I cancel a locker rental order?**
The locker automatically reverts to the previous member and expiry date recorded on the order at the time of creation.

**Can I transfer a member to a locker in a different branch?**
No. Transfers are restricted to lockers within the same branch configuration.

**The Show Locker button is red — what does that mean?**
At least one of the member's lockers is expiring within 30 days or has already expired. Click the button to see which locker needs renewal.

**Who can block a locker?**
Only **Branch Managers** can toggle the blocked status on a locker.

**Can I assign a locker to a member without creating a sale order?**
Yes. Branch Managers can assign a member and set an expiry date directly through the **Update Member Locker** popup without going through a rental sale order.

**I clicked a locker cell and got a "wrong branch" warning — what does that mean?**
Your currently active company does not match the branch that owns that locker configuration. You can only modify lockers that belong to your active branch. Switch to the correct company and try again.

**Can I rent a locker for a new member directly from the grid, without saving first?**
Yes. On an empty locker, open the popup, select a member in the **Member** field, and the **Rental** button appears immediately. Click it to open the Renew Rental wizard without having to save the popup first.
