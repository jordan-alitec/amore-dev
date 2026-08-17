# Sale Commission Process

This document outlines the commission process structure built within the `am_sale_commission` module. Commission calculations distinguish between two main types of employees: **Consultants** and **Therapists/Body Therapists**, calculating their earnings differently.

Commission calculation relies on a **Commission Report** (`commission.report`) that administrators generate for a given month. 

## 1. Consultant Commission Workflow

Consultants’ commissions rely heavily on a **Target vs. Achieved** framework. Calculations evaluate their performance against personal targets (`employee.target.line`) and overall branch targets (`branch.target`).

- **Baseline Rate:** Consultants have personal sales targets. If they don't achieve their target, they receive a "base rate" commission percentage on their sales. If they meet or exceed it, they receive a higher "achieved rate".
- **Branch Performance Bonus:** Additional percentage bonuses are stacked on top of their personal commissions if their *Branch* performs well:
   - Branch hits **85% to 100%** of its target: +0.5% rate.
   - Branch hits **>100%** of its target: +2.0% rate.
- **Wellness vs Fitness:** Commissions are independently evaluated for specific sale categories like "Wellness Packages" versus "Fitness Packages". Furthermore, hitting branch targets for "Wellness Products" unlocks additional top-up commissions and shared target pools among consultants.

## 2. Therapist & Body Therapist Workflow

Therapists and Body Therapists earn commissions primarily through **Service Delivery** and **Referrals/Sales**:

- **Service Provided:** The system looks up `package.usage` records for the calculation period. For every service they deliver, a baseline amount is aggregated based on the service's configured commission value (`qty * service_commission_1`).
- **Range Minimum Bonuses:** If the total baseline value of services provided surpasses a specific threshold (configurable differently for spa vs body therapies), they unlock additional percentage multipliers on their service earnings. These multipliers are further increased if the branch meets its overall package sales target.
- **Referral Commission:** Therapists can earn commissions on Spa Packages they helped refer. The system fetches attributed referrers from `staff.commission.line` to process this payout pool.
- **Product Sales Bonus:** They also earn a flat commission rate on wellness products sold. If the branch reaches its sales targets for wellness products, their product sales commission rate increases with an additional bonus percentage.

## 3. Exceptions & Exclusions

Through the `am_sale_commission_payment` bridge module, the system manages exclusions that bypass standard commission generation logic:
- **Deposit Paid:** Any sale order line categorised as a deposit payment (`am_line_type == 'deposit_paid'`) is intentionally skipped during commission allocation. The manual commission consultant UI assignment block is also hidden directly for these items in the Point of Sale interface.

## 4. Multi-Payment / IHP Compatibility

To accurately track commissions originating from In-House Payment Plans (where invoices are paid incrementally over several months), the system natively utilizes an **incremental chunk structure**:
- Whenever an invoice is successfully paid against an order, an automated hook triggers `compute_commission_amount_paid()`.
- The system scans the individual `account.payment` records mapping to the order's invoices.
- It dynamically generates a unique `staff.commission.line` representing exactly the proportional cash value collected by that specific payment event. 
- *Chronology Check:* The generated commission line adopts its `commission_date` identically from the `payment.date`. Because monthly commission targets explicitly group by this `commission_date` and sum the `paid_amount`, multi-month instalments organically split a consultant's earnings across the exact months the cash is successfully collected!

> [!WARNING]
> **Data Immutability (Soft Deletes):** Because generated `staff.commission.line` rows map chronologically into finalized monthly payroll reports, the system fundamentally enforces strict immutability. If a sales order is cancelled, or if a manager "unlocks" commissions to reassign them, existing commission rows are **never** unlinked or deleted. Instead, the system issues a soft-delete (`state = 'cancelled'`). The attribution reporting engine `get_attributed_sale()` is strictly engineered to evaluate only active rows (`state = 'normal'`), flawlessly excluding cancelled rows while permanently preserving the historic audit trail.

## 5. Record Keeping

Once the `commission.report` completes calculation for the month, it stores individual `employee.commission` records. These contain:

1. **Commission Amount:** The final quantitative payout aggregated for the employee within the month.
2. **Note:** A human-readable multi-line note string with detailed line-by-line step calculations, so that staff and managers can transparently audit how the commission figure was reached.
3. **Calculation Details:** A technical JSON field that permanently records raw technical metrics like percentage goals, achievement thresholds, and specific performance figures for historical reference and tracking.
