# Sale API Process

This document describes the recommended sale flow for mobile integration.

## Overview

1. Create quotation with `POST /amore/api/sales/create-order`.
2. Process payment with `POST /amore/api/sales/process-payment`.
3. During payment processing, the API confirms the quotation, creates/posts invoice, and registers payment.

## Step 1: Create Order (Quotation)

Endpoint: `POST /amore/api/sales/create-order`

### Purpose
- Create a draft sale quotation from package/product lines.
- Return the created order payload including:
  - `order.id` (numeric sale order ID)
  - `order.name` (display reference)
  - `order.state` (usually `draft`)
  - `final_amount` and `payment_required`

### Important
- Use `order.id` from the response for the next step.
- Do not rely on display name for integration logic.

## Step 2: Process Payment

Endpoint: `POST /amore/api/sales/process-payment`

### Required Request Fields
- `order_id`: preferred numeric sale order ID from Step 1.
- `membership_id`: member code.
- `payments`: non-empty array with amount and payment details.

### Optional Request Fields
- `is_custom_payment`: boolean, defaults to `false`.
  - `false`: ignore `payment_method` journal matching and use the invoice company's configured Mobile API Default Payment Journal.
  - `true`: use `payment_method` matching to find the journal with the current custom-payment behavior.

### Order Lookup Behavior
- Preferred: search by sale order `id` (numeric).
- Backward compatibility: if `order_id` is non-numeric, fallback search by `name`.
- Always scoped by `membership_id` partner for safety.

### What the API Does
1. Validates member and payment payload.
2. Finds quotation/order by `order_id`.
3. If quotation is still `draft`/`sent`, confirms it.
4. Creates customer invoice if missing.
5. Posts invoice if draft.
6. Registers payment using either:
   - the company-configured Mobile API Default Payment Journal when `is_custom_payment` is `false`, or
   - payment-method journal matching when `is_custom_payment` is `true`.
7. Returns payment result:
   - `payment_status` (`completed` or `partial`)
   - `order_status`
   - `order_id` and `order_name`
   - `invoice_id`, `invoice_name`
   - `total_paid`, `remaining_amount`

## Recommended Client Flow
1. Call create-order.
2. If `payment_required` is `true`, call process-payment using `order.id`.
3. Store both `order.id` and `order.name` in client records.
4. Treat `order.id` as the integration key.

## Notes

- Using numeric `order.id` avoids issues when quotation name is still "NEW" or not finalized yet.
- If full payment is not made, API may return `payment_status = partial`.
