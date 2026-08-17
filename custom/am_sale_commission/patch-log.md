# Patch Log

## 2026-04-28 - Commission Test Stability Cleanup

## What changed
- Removed unsupported `tracking=True` from `staff.commission.line.state`.
- Made commission wizard product-commission defaults prefer the newest matching config record.

## Why
- Odoo 16 warned that `tracking` was not valid on `staff.commission.line.state`.
- Existing test data can contain duplicate commission config names, so the wizard default lookup needed deterministic ordering.

## Files touched
- `models/staff_commission_line.py`
- `wizards/wiz_commission_config.py`

## Verification
- `python3 -m py_compile` passed for the touched Python files.
- Full `am_unit_test` run passed with `0 failed, 0 error(s)` across 67 post-tests.

## Remaining risks
- Duplicate commission config rows are still allowed by the model; this patch only makes reads deterministic.

## 2026-06-29 - Enforce commission lock capability by month

Datetime: 2026-06-29 12:47:11 +08

## What changed
- Added commission lock/unlock permission checks that distinguish current-month actions from after-month-end actions.
- Preserved automatic commission locking during invoice payment by using an internal context bypass.
- Bumped the module version from `16.0.0.0.0.4` to `16.0.0.0.0.5`.

## Why
- Commission changes after month-end need tighter access than normal current-month commission locking.

## Files touched
- `models/sale.py`
- `models/account_move.py`
- `__manifest__.py`
