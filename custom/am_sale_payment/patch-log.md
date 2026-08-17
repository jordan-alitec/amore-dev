## 2026-07-08 - Skip emailed receipt when company sender is missing

Datetime: 2026-07-08 11:25:57 +08

### What changed
- Updated sale payment receipt emailing to require only the customer email and use company email as sender.
- Skipped sending quietly when the invoice company has no email configured.
- Bumped the module version from `16.0.0.0.0.7` to `16.0.0.0.0.8`.

### Why
- Receipt emailing should no longer fail because invoice-user or current-user email is missing, and it should not raise sender errors when no company sender exists.

### Files touched
- `wizards/wiz_sale_payment.py`
- `__manifest__.py`
## 2026-07-02 - Show sale order on payment list

Datetime: 2026-07-02 11:15:57 +08

### What changed
- Added a computed `sale_order_id` field on payments using reconciled invoice sale lines.
- Added `sale_order_id` to the account payment tree as an optional hidden column.
- Bumped the module version from `16.0.0.0.0.6` to `16.0.0.0.0.7`.

### Why
- Staff need an optional payment-list column to trace payments back to their related sale order.

### Files touched
- `models/account_payment.py`
- `views/account_payment.xml`
- `__manifest__.py`
