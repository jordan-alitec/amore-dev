# Patch Log

## 2026-07-08 - Skip manual receipt email when company sender is missing

Datetime: 2026-07-08 11:25:57 +08

## What changed
- Updated the manual receipt email action to skip sending quietly when the invoice company has no email configured.
- Bumped the module version from `16.0.0.0.0.1` to `16.0.0.0.0.2`.

## Why
- Manual receipt emailing should follow the same company-email-only sender rule without raising sender-address errors.

## Files touched
- `wizard/wiz_print_receipt.py`
- `__manifest__.py`

## 2026-05-19 - Show suspension period in POS order lines

## What changed
- Updated the POS order line display to include custom sale line descriptions.
- Kept standard product-only lines from showing duplicate product text.
- Bumped the module version for deployment tracking.

## Why
- Package suspension sale lines already store the suspension period in their line description, but the POS order panel did not render that detail.

## Files touched
- `models/sale_order_line.py`
- `__manifest__.py`

## Remaining risks
- Other custom sale lines with meaningful descriptions will also show those descriptions in the POS order panel, which is intentional but slightly broadens visible detail.

## 2026-04-29 - Default POS orders to this month

## What changed
- Set the POS Orders action to open with the "This Month" search filter selected by default.
- Added a sale order search filter for the current month range.
- Swapped the POS Orders tree columns so Order Date appears before the order reference Number.

## Why
- The POS orders list should open on the most relevant time window by default.
- Users wanted the list columns to match their preferred reading order.

## Files touched
- `views/menus.xml`
- `views/sale_order_views.xml`

## Remaining risks
- The default month filter depends on the standard `sale.view_sales_order_filter` search view remaining available for inheritance.
