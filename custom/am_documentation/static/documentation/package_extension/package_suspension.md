# Package Suspension — User Guide

## Overview

A **Package Suspension** freezes a member's fitness package for a **future** planned period (e.g. upcoming medical leave, travel). The member's current active package is extended by the exact number of suspended days so no validity is lost.

For periods that have **already occurred** in the past, use [Package Extension](package_extension.md) instead.

---

## Roles

| Role | Responsibilities |
|---|---|
| **Staff / Manager** | Creates, confirms, and cancels suspensions |

---

## Workflow

```
New → Done
   ↘ Cancelled  (from Done — full reversal)
```

---

## Step-by-Step Guide

### 1. Creating a Suspension

1. Go to **Fitness → Packages → Package Suspension**
2. Create a new record and fill in:
   - **Member**
   - **Date From** and **Date To** — the planned suspension period. The start date must be in the future.

---

### 2. Confirming a Suspension

Two paths are available from **New** status:

#### Create Sale Order *(standard — with fee)*

Click **Create Sale Order** to apply the suspension and generate a sale order for the suspension fee in one step.

- The member's current active package is extended by the suspension duration
- A sale order is created and linked to the suspension record
- The suspension moves to **Done**

Use the **Sale Orders** smart button to open the linked sale order.

#### Confirm *(fee waived)*

Click **Confirm** to apply the suspension without any charge.

A warning dialog appears: *"This will create a suspension without any fee."* Click **Confirm** in the dialog to proceed, or **Cancel** to go back.

- The member's current active package is extended by the suspension duration
- No sale order is created
- The suspension moves to **Done**

---

### 3. Cancelling a Suspension

1. Open the suspension in **Done** status
2. Click **Cancel**

The system will:
- Reverse the package extension and restore the original expiry date
- Cancel any linked sale orders
- Mark the suspension history record as cancelled

---

## How the Extension is Calculated

**Days added** = Date To − Date From + 1 (inclusive)

**New "Used by Date"** = Current "Used by Date" + days added

The member's **current active** package is extended.

> **Safeguards — the system will refuse to proceed if:**
> - The suspension start date is today or in the past (use Package Extension instead)
> - The member has no current active fitness package
> - The member has confirmed class bookings during the suspension period
> - Another confirmed suspension already overlaps with the selected period

---

## Status Reference

| Status | Meaning |
|---|---|
| **New** | Suspension created, pending confirmation |
| **Done** | Suspension applied — package "Used by Date" updated |
| **Cancelled** | Suspension reversed — original package dates and sale orders restored |

---

## Action Log

Every package date change is recorded in the **Actions** tab of the suspension record. Each entry shows:

- The affected package
- The original date (Date 1) and the new date (Date 2)
- Whether the action is active or has been reversed (Cancelled)

---

## Frequently Asked Questions

**Can I suspend a package that has already started in the past?**
No. Package Suspension is for future periods only. For missed periods in the past, use [Package Extension](package_extension.md).

**What if the member has upcoming class bookings during the suspension period?**
The system will block confirmation until those bookings are cancelled. Cancel the bookings first, then confirm the suspension.

**Can I suspend the same period twice?**
No. The system blocks confirmation if any confirmed suspension already overlaps with the selected period.

**The member is not being charged — which button should I use?**
Click **Confirm** instead of **Create Sale Order**. A warning will inform you that no fee will be collected before you proceed.
