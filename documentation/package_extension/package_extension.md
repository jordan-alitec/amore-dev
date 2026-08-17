# Package Extension — User Guide

## Overview

A **Package Extension** compensates a member for a **past** period during which they could not use their fitness package (illness, travel, gym closure, etc.). The extension adds the exact number of missed days back onto the package's "Used by Date".

For **future** suspension periods (planned leave), use [Package Suspension](package_suspension.md) instead.

Extensions can be created in two ways:

| How | Who |
|---|---|
| Staff creates a past-period extension from the Package Extension menu | Staff / Manager |
| A class booking is cancelled with compensation — 1 day is added automatically | Staff |

---

## Roles

| Role | Responsibilities |
|---|---|
| **Staff / Manager** | Creates, tests, approves, and cancels extensions |

---

## Workflow

```
New → (Testing) → Approved
               ↘ Cancelled  (from Approved — full reversal)
```

**Testing** is an optional dry-run step that validates the request and previews the outcome without changing any dates.

---

## Step-by-Step Guide

### 1. Creating an Extension

1. Go to **Fitness → Packages → Package Extension**
2. Create a new record and fill in:
   - **Member**
   - **Missed Period Date Start** and **Missed Period Date End** — the dates the member could not use the gym. The end date must be strictly before today.
3. Save the record.

---

### 2. Running a Test (Recommended)

Before approving, click **Testing** to validate the request without changing any dates.

The system will:
- Confirm there are no recorded usages during the missed period
- Identify the package that was active at the start of the missed period
- Calculate the new expiry date
- Post a chatter message describing the planned change

If another active package has a start date that falls before the new expiry date, an **orange warning banner** appears at the top of the form listing the overlapping package(s). You will need to handle those packages manually (e.g. via [Reassign Deductions](#reassign-deductions-on-a-service-package)) before or after approving.

Use **↻ Refresh Overlapping** on the banner at any time to re-check after making adjustments.

---

### 3. Approving an Extension

1. Open the extension in **New** status
2. Click **Approve**

The system will run the same checks as Testing, then extend the package's "Used by Date" by the number of missed days. An entry is recorded in the **Service Package Actions** tab for audit purposes.

---

### 4. Cancelling an Approved Extension

If an extension was approved in error:

1. Open the extension in **Approved** status
2. Click **Cancel**

The system will reverse all package date changes recorded in the **Service Package Actions** tab and restore the original expiry dates.

---

### 5. Booking Cancellation with Compensation (Staff)

When cancelling a class booking on behalf of a member, staff can grant a one-day extension:

1. Open the **Class Booking** record
2. Click **Cancel with Extension**

The system immediately adds 1 day to the member's package "Used by Date". No approval step is needed.

---

## How the Extension is Calculated

**Days added** = Missed Period End − Missed Period Start + 1 (inclusive)

**New "Used by Date"** = Current "Used by Date" + days added

The system locates the package that was active at the **start** of the missed period and extends that package.

> **Safeguards — the system will refuse to proceed if:**
> - The missed period end date is today or in the future
> - The member has confirmed package usages during the missed period
> - No active package can be found at the start of the missed period

---

## Overlapping Packages

If the calculated new expiry date overlaps with the start date of another active package, the warning banner lists those packages. The system does **not** automatically adjust the other package — this must be done manually.

The recommended action is to use **Reassign Deductions** on the other (newer) package to move its deductions back to the extended (older) package. See [Reassign Deductions](#reassign-deductions-on-a-service-package) below.

---

## Status Reference

| Status | Meaning |
|---|---|
| **New** | Extension created, pending test or approval |
| **Approved** | Extension applied — package "Used by Date" updated |
| **Cancelled** | Approved extension reversed — original dates restored |

---

## Action Log

Every package date change is recorded in the **Service Package Actions** tab. Each entry shows:

- The affected package
- The original date (Date 1) and the new date (Date 2)
- Whether the action is active or has been reversed (Cancelled)

---

---

# Reassign Deductions on a Service Package

## Overview

**Reassign Deductions** moves `package.usage` records from one fitness package to another for a given date range. It is typically used after a Package Extension, to transfer the deductions that were recorded on a newer package back to the older (now-extended) package.

The button is available on the **Service Package** form and is only visible when the package has recorded deductions.

---

## When to Use

Use Reassign Deductions when:

- A member renewed to a new package while their old package was being extended
- Deductions that occurred after the old package's original expiry now need to be counted against the old (extended) package instead of the new one

---

## Step-by-Step

1. Open the **Service Package** form for the **source** package (the one that currently holds the deductions you want to move)
2. Click **Reassign Deductions**
3. In the wizard:
   - **Destination Package** — the package to move deductions to
   - **From Date / To Date** — the date range of deductions to move
4. Review the preview showing how many deductions are in range
5. Click **Confirm**

---

## How the Transfer Works

- Deductions are transferred **oldest first** (chronological order)
- The transfer stops when either all deductions in range have been moved, or the destination package has **no remaining quantity**
- For each moved deduction: the source package's quantity is refunded, and the destination package's quantity is re-deducted
- Linked records (class bookings, gym usages, gym entry logs) are automatically re-pointed to the destination package

## What Happens to the Source Package After Transfer

**If all deductions have been moved** (no remaining usages):
- The source package is reset to **New**
- Start date, expiry date, and extended date are all cleared

**If some deductions remain on the source:**
- **Start Date** is set to the deduction date of the earliest remaining usage
- **Expiry Date** is recalculated as: Start Date + original package duration
- The extended date recomputes automatically from the new expiry date

---

## Frequently Asked Questions

**What if the destination package does not have enough quantity for all deductions?**
The system transfers as many deductions as the destination can absorb (oldest first) and stops. The remaining deductions stay on the source package.

**Are class bookings and gym entry logs updated?**
Yes. All linked class bookings, gym usages, and gym entry logs within the date range are automatically re-pointed to the destination package.

**Can I reassign deductions between packages belonging to different members?**
No. Source and destination must belong to the same member.
