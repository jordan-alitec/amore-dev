# In-House Payment Plan (IHP)

## Part 1: End-User Guide

The **In-House Payment Plan (IHP)** feature allows customers to pay for their service or wellness packages in flexible, monthly instalments rather than a single upfront lump sum. 

### How It Works For The Customer
When a customer opts for an instalment plan, their total order cost is divided into scheduled monthly payments. They will receive an initial invoice for the first instalment (due today), and subsequent invoices will be generated for the remaining months automatically. 

### How to Apply an Instalment Plan (Staff)
1. **Create the Order:** Add the desired Service or Wellness packages to the customer's cart in the POS/Sales Order.
    > [!IMPORTANT]  
    > **Physical Products are Not Allowed.** The system will block the usage of an In-House Payment plan if the sales order contains any physical, tangible products. IHP is exclusively for services and packages.
2. **Select IHP:** On the Sales Order form, check the **"In-House Payt Plan"** checkbox.
3. **Choose the Plan Term:** Select the specific plan template from the "In House Payment Plan" dropdown (e.g., "3 Months Plan", "6 Months Plan").
4. **Confirm & Process:** When you click **Confirm and Pay**, the system will automatically:
    - Apply any existing vouchers or deposit balances explicitly to the *first* instalment invoice.
    - Generate a series of partial down-payment invoices for the remaining term, scheduled exactly one month apart.
    - Output a neat "Payment Schedule" text block directly on the customer's invoice so they understand when future payments are due.

### Package Usage Limitations (The 70% Rule)
When a package is purchased via an In-House Payment Plan, the system restricts how much of the package the member can actually use until the plan is fully paid off. 

> [!WARNING]  
> If the sales order is not 100% paid, the member is **only allowed to use up to 70%** of the proportion they have paid for.

**Example Scenario:**
- A customer buys a **10-session** Service Package for **$1,000** using an IHP.
- They have paid **$500** (50% of the total cost).
- Unrestricted, they would be entitled to 5 sessions.
- Because of the IHP limit, they are restricted to 70% of that paid proportion.
- **Allowed Usage:** `(500 / 1000) * 10 * 0.7` = **3.5** (rounds down to **3 sessions**).

Once the `paid_amount` perfectly matches the total cost, this throttling restriction is instantly lifted, and they immediately gain access to 100% of their remaining package balance. This rule applies equally to both **Fitness** and **Wellness** packages.

### Invoice Presentation
To ensure customers understand exactly what they are receiving, every partial invoice lists *all* the original services they bought (for transparency), immediately followed by an offset/reversal line, leaving only the required instalment amount payable for that specific month.

---

## Part 2: Technical Documentation

The `am_sale_payment` module manages the generation of monthly invoices mimicking a deferred payment ledger.

### Data Models
- `in.house.plan`: The template model defining an active plan (e.g., "12 Months Instalment").
- `in.house.plan.line`: The child matrix dictating the sequential breakdown of the plan. It features:
  - `sequence`: Ordering (e.g., 10, 20, 30).
  - `percentage`: The fractional slice of the subtotal due for this interval (e.g., 33.33%).

### Execution Flow (`sale.py`)

When an order containing an active `ihp_id` is processed via `button_payment()` -> `payment_processing()`:

1. **Validation (`action_confirm`)**: 
   The system raises a `UserError` if any line is of type `product` and `price_subtotal > 0`, explicitly forbidding tangibles on IHP.
   
2. **First Invoice Execution (`_create_multiple_down_payment`)**:
   - Computes `net_amount = amount_untaxed - voucher_amount`.
   - Fetches the `0`th index of `line_ids`.
   - Creates the first invoice using `sale.advance.payment.inv` (Fixed Amount) with the calculation: `(percentage / 100 * net_amount) + voucher_amount`.
   - *Voucher/Deposit Reconcilation:* If vouchers exist, the wizard forcibly generates `account.payment` inbound records connected to the `voucher_journal_id` and instantaneously reconciles them (`_get_line_to_reconcile()`) against the first invoice.

3. **Subsequent Iterations (`_create_down_payment_except_last`)**:
   Loops through indices `1` to `count - 2`. It generates consecutive `fixed_amount` down-payment invoices. The `invoice_date` is recursively bumped by `relativedelta(months=1)`.

4. **Trailing Balance Settlement**:
   The very last invoice explicitly deviates from the `fixed_amount` logic. Instead, it utilizes `advance_payment_method = 'delivered'` strictly commanding Odoo to invoice the residual unbilled amount. This acts as a safeguard against algorithmic floating-point errors, ensuring the overall ledger identically balances.

5. **Visual Formatting (`_add_all_sale_line_with_reversal`)**:
   To present an intuitive document rather than a generic "Down Payment" line, the algorithm edits the `invoice_line_ids` post-creation:
   - Replicates identical copies of the `sale.order.line` items onto the invoice.
   - Appends a single negative reversal `line_section` of `-total_untaxed` to perfectly neutralize the ledger impact of the replicated items.
   - Re-sequences the ledger. This guarantees the customer sees exactly what services map to the overarching contract without corrupting the financial double-entry.

### Usage Restrictions (`member_package.py`)

A critical component of IHP is limiting package consumption prior to full settlement. The module overrides the baseline quantity and credit calculation methods in `credit.package` and `service.package`:
- `_calculate_available_credit()`
- `_calculate_available_qty()`

If evaluating a package bounded to an active `ihp_id` where `paid_amount < sale_amount`, it injects a 70% threshold algorithm:
`Usage Limit = (Paid / Total Sale) * Total Configured Package Value * 0.7`

Because these overrides hook into the root package calculation pipelines, this restriction applies sitewide to all divisions (fitness and wellness) automatically, preventing customers from aggressively exhausting packages that they haven't paid off.
