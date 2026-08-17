# Commission Process: End-User Guide

This guide explains how sales commissions are recorded, locked, and distributed over time within the Point of Sale system, specifically focusing on complex scenarios like In-House Payment Plans (IHP).

## 1. Standard Commission Locking

When a customer pays for a service or package, the system evaluates the sale to generate a commission for the participating Consultants and Therapists.

1. **Assign Staff:** On the sales order, you click the "Commission" button to assign the primary/secondary Consultants and Therapists involved in the sale.
2. **Lock Commissions:** Once the sale is finalized, you must click **"Lock Commission"**. 
3. **Tracking:** The system calculates the total baseline commission the staff is entitled to (the *Total Allocated Amount*) and adds it to the employee's active Monthly Commission Report.

---

## 2. In-House Payment Plans (Multi-Month Payouts)

When a customer purchases a package using an **Instalment Plan (IHP)**, they don't pay the total amount upfront. Because the company collects the cash incrementally, **staff commissions are also released incrementally as the customer pays.**

### How It Works Automatically
When you click **"Lock Commission"** on an IHP order, the system doesn't immediately give the consultant 100% of the commission. Instead, it securely ties the consultant to the ledger and watches the customer's monthly instalment invoices.

Every time the customer pays their monthly invoice, the system automatically detects the cash flow and "spawns" a new chunk of commission mapped directly to the day the payment cleared.

### 🌟 Real-World Example

**The Sale:** 
On **January 1st**, Consultant Sarah sells a **$1,000** Fitness Package to a customer. 
The total commission owed to Sarah is **$100**. 
The customer uses a 10-Month IHP Plan ($100 per month). 

**The Payout Schedule:**
1. **January 1st (Instalment 1):** The customer pays the first $100 invoice. 
    - *System Action:* Realizing 10% of the order was paid, the system automatically spawns a commission record giving Sarah **$10**. This $10 appears on Sarah's **January** payroll report.
2. **February 1st (Instalment 2):** The customer returns and pays the next $100.
    - *System Action:* The system detects the new payment and seamlessly spawns a *second* commission record for another **$10**, distinctly dated February 1st. This natively appears on Sarah's **February** payroll report.
3. This sequence repeats automatically mathematically until the package is 100% paid off and Sarah has received her full $100 across the active months!

---

## 3. Correcting Mistakes (Unlocking)

Sometimes, a manager might assign the wrong consultant to a sale and only realize the mistake a month later. 

### What You Do
If the wrong staff member was assigned, you simply:
1. Open the Sales Order.
2. Click **"Unlock Commission"**.
3. Select the correct Consultant/Therapist.
4. Click **"Lock Commission"** again.

### What Happens Behind The Scenes (Soft Deletes)
Because historical commissions may have already been published in a previous month's payroll report, **the system strictly forbids deleting past data.** 

When you click "Unlock", the system issues a **"Cancellation Status"** to all the mistakenly generated commission chunks from past months. This permanently preserves the historical audit trail so administrators can see exactly who made the mistake and when it was voided.

When you click "Lock" again, the system comprehensively rescans the entire ledger history and instantaneously retroactively spawns brand new commission chunks for the natively assigned Consultant, neatly matching the original payment dates!
