## 2026-05-19

- Made `reason` a required parameter for `/amore/api/package-extension/create`.
- Rejects missing, blank, or whitespace-only reason values with `reason is required`.
- Updated the mobile API documentation to mark `reason` as required.
- Kept package extension creation, date validation, and attachment handling unchanged.

## 2026-04-28

- Added outbound payment mismatch validation to the mobile sales payment flow so Odoo sale order `amount_total` is treated as the source of truth before invoice/payment registration.
- Added a clear validation error message for payment amount mismatches, including sale order `amount_total`, incoming payment amount, untaxed amount, tax amount, and difference.
- Kept the change backward compatible by preserving the existing sale-order lookup, invoice creation, and payment registration flow when totals match.

## 2026-04-29

- Updated the wellness service booking cancellation API so `confirmed` bookings can be cancelled when they are outside a configurable lead-time window.
- Added `amore.wellness_confirmed_cancel_limit_hours` with a safe default fallback of 24 hours when the config value is missing or invalid.
- Preserved the existing API response style and kept the change limited to the cancellation endpoint in `am_mobile_api`.

## 2026-05-05

- Updated `/amore/api/sales/products` so `branch_code` is no longer required and legacy `branch_code` values are ignored.
- Changed product `on_hand` output to sum stock across all active branches.
- Added cross-branch stock validation to `/amore/api/sales/create-order` for product lines before creating sale order lines.
- Kept package creation, payment flow, order company selection, and delivery behavior unchanged.

## 2026-05-11

- Added optional `status=waitlist` / `status=waiting_list` filtering to `/amore/api/members/booking`.
- Kept existing booking-history calls backward compatible by returning all statuses when `status` is omitted.
- Returned `state: "waitlist"` for waitlisted booking-history rows when the waitlist filter is used, while preserving existing service booking state normalization for other calls.
- Updated the mobile API documentation example to include the new optional waitlist status parameter.

## Remaining risks

- Manual API calls with a valid API key are still recommended to confirm response payloads for the mobile client.
