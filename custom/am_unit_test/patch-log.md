# Patch Log

## 2026-07-02 - Cover suspension-specific class booking errors

Datetime: 2026-07-02 09:55:50 +08

## What changed
- Added regression coverage for suspension block message formatting.
- Added backend class booking create coverage for suspension-period errors.
- Added mobile fitness class booking API coverage for the same suspension-period error.
- Bumped the module version from `16.0.1.0.2` to `16.0.1.0.3`.

## Why
- The class booking suspension error should stay consistent across backend and mobile paths.

## Files touched
- `tests/test_fitness.py`
- `tests/test_mobile_api.py`
- `__manifest__.py`

## 2026-05-19 - Cover completed class booking check-in

## What changed
- Added regression coverage for the completed-state Branch Manager booking button.
- Added coverage that completed class show-up moves directly to attended and creates/uses the package usage deduction.

## Why
- Completed class walk-in bookings should not remain pending in `show_up`; they should behave like attended bookings immediately.

## Files touched
- `__manifest__.py`
- `tests/test_fitness.py`

## Remaining risks
- The test covers the backend and view arch; it does not click through the browser UI.

## Mobile Profile Update Sync Regression

Datetime: 2026-05-25 17:29:09 +08

What changed:
- Added regression coverage for the member profile update API payload.
- Verified the configured endpoint and authorization header are used.
- Bumped the `am_unit_test` manifest version.

Why it changed:
- The external profile sync should keep a stable payload contract when member
  profile fields are updated from Odoo.

Files touched:
- `tests/test_mobile_api.py`
- `__manifest__.py`

## 2026-05-19 - Cover employee role import maintenance

## What changed
- Added regression coverage for XML-RPC style employee role workbook import.
- Added assertions for stored imported role values and essential sale/invoice
  permissions.
- Added coverage for JSON-backed permission reapplication.
- Added menu visibility assertions for employee viewer and role-driven module
  visibility groups.

## Why
- The employee import flow now controls both permission groups and home-page
  module visibility, so future mapping edits need automated coverage.

## Files touched
- `__manifest__.py`
- `tests/test_employee_role_import.py`

## Remaining risks
- The tests validate representative role mappings rather than every role in
  the JSON file.

## What changed
- Added a dedicated `am_unit_test` addon to centralize Amore regression coverage.
- Added focused test files for API keys, auth IP, POS terminal context, package extension lifecycle, commission config, discount, referral, loyalty, sale payment, fitness helpers, PT helpers, wellness helpers, locker flows, and stock request flows.
- Added module documentation under `documentation/document.md`.
- Added a PT availability regression test that verifies booking checks respect the booking company context.

## Why
- The project needed one installable place to run system-level checks against the current Odoo 16 custom modules.
- The new suite locks down existing behavior and makes future changes easier to verify.

## Files touched
- `__manifest__.py`
- `__init__.py`
- `tests/__init__.py`
- `tests/common.py`
- `tests/test_*.py`
- `documentation/document.md`
- `tests/test_personal_trainer.py`

## Verification
- `python3 -m py_compile` passed for the touched Python test files.
- Full Odoo test run via `docker compose up -d --force-recreate` completed with `0 failed, 0 error(s)` for `am_unit_test`.

## Remaining risks
- Browser-only portal and HTTP flows still need dedicated `HttpCase` coverage.
- Some scenario coverage is split across helper tests rather than a single end-to-end business flow.

## 2026-04-28 - Fitness Usage Source Regression

## What changed
- Added a regression test for `package.usage.fitness_usage_source`.
- Covered the case where one usage is linked by both a class booking and a gym check-in.

## Why
- Package Usage needed a clear source label without changing the existing same-day deduction reuse behavior.

## Files touched
- `tests/test_fitness.py`

## Verification
- `python3 -m py_compile` passed for the touched test file.
- Full `am_unit_test` run passed with `0 failed, 0 error(s)` across 67 post-tests.

## Remaining risks
- The test uses direct SQL to create the `gym.usage` link so it can isolate display behavior without invoking gym package eligibility rules.

## 2026-07-02 - Cover second fitness package booking block

Datetime: 2026-07-02 10:21:46 +08

### What changed
- Added a regression test for class booking when a member has an active fitness package and a second `new` fitness package.
- Bumped the module version from `16.0.1.0.3` to `16.0.1.0.4`.

### Why
- Booking validation should reject the second package scenario before package usage consumption.

### Files touched
- `tests/test_fitness.py`
- `__manifest__.py`
