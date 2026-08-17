# Fitness Package — Business Rules

## What is an Active Package?

A member's **active package** is the fitness service package that is currently valid and has remaining entries. Only one active package can exist per member at any given time.

For a package to be considered active, all of the following must be true:

- It belongs to the **Fitness** division
- Its status is **Valid** or **Extended**
- Its **Used by Date** is today or in the future
- It has a **remaining quantity greater than zero**

When multiple packages meet these conditions (which should not normally occur), the system selects the one with the earliest Used by Date.

### Package Dates

Each package has two key dates:

| Date | Meaning |
|---|---|
| **Expiry Date** | The original end date of the package as sold |
| **Used by Date** | The effective end date after extensions and penalty adjustments |

The Used by Date is always what the system checks for validity. It can be pushed further into the future through extensions, or pulled earlier through no-show penalties.

---

## How Deductions Work

A deduction reduces the remaining quantity on a package by 1 entry. Deductions are linked to a **Package Usage** record that groups all class attendance on the same calendar day into a single deduction.

### When a Deduction Occurs

A deduction is triggered when a member is marked as **Attended** for a class. This happens when:

1. The booking is in **Booked** state
2. Staff marks the member as **Show Up** at the desk
3. The class is closed out — the booking moves to **Attended** and the package is deducted

No deduction happens at the time of booking. The entries are only committed when attendance is confirmed.

### One Deduction per Day

Regardless of how many classes a member attends on the same day, only **one entry is deducted** per day from the package. If a member attends two classes on the same day, both bookings share the same Package Usage record, and the package is deducted only once.

### No-Show (Forfeited) Behaviour

If a member books a class and does not show up, the booking is marked **No Show** (Forfeited).

The consequence depends on the package type:

| Package Type | No-Show Consequence |
|---|---|
| **Entry/Unit** (counted entries) | 1 entry is deducted from the package |
| **Unlimited** (time-based) | 1 **penalty day** is deducted from the Used by Date |

For unlimited packages, penalty days shorten the effective validity of the package rather than reducing a count.

### Cancellation

If a booking is cancelled before the class (state: Booked, Waiting List, or Show Up), **no deduction is made**. The package is not affected.

If a booking is cancelled after it was marked Attended, the Package Usage is reversed and the entry is returned to the package.

---

## Booking Eligibility

When a member tries to book a class, the system checks whether they have a valid package for the booking date. The check considers:

- The package must cover the booking date (start date ≤ booking date ≤ Used by Date)
- The remaining quantity after accounting for all existing confirmed bookings must be greater than zero
- The member must not be under a suspension during the booking date
- For **peak-period** classes, only packages flagged as **Normal** class period type are accepted (Non-Peak packages cannot be used for peak classes)

---

## Package Suspension

If a member's package is suspended, the suspension period is tracked separately as a **Suspension History** record. During a suspension, the member cannot book classes. The package validity is normally extended to compensate for the suspension period, handled separately through the Package Extension process.

---

## Package Extension

A Package Extension record is used to push the Used by Date forward to compensate for a period during which the member could not use their package. Extensions are reviewed and approved by management before they take effect.

Once approved, both the package active at the time of the missed period and the member's current active package (if different) are extended by the same number of missed days.

Extensions can be cancelled, which reverses the date adjustment and restores the original Used by Date.
