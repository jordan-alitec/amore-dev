# Patch Log

## 2026-07-01 - Load service package views before usage inherits

Datetime: 2026-07-01 07:12:36 +08

What changed:
- Loaded `views/service_package.xml` before `views/package_usage.xml`.
- Bumped the module version from `16.0.0.0.1.3` to `16.0.0.0.1.4`.
- Files touched: `__manifest__.py`.

Why:
- Stale database inherits could fail validation before the service package view was refreshed.

## 2026-06-26 - Auto-waitlist mobile wellness monthly overflow

Datetime: 2026-06-26 15:54:30 +08

What changed:
- Split mobile wellness monthly booking counts into normal bookings and waiting-list overflow bookings.
- Allowed the first monthly overflow booking to be created as `waiting_list`.
- Blocked additional waiting-list overflow bookings for the same member/month.
- Added regression tests for direct waiting-list validation, backend booking bypass, and wizard auto-waitlist behavior.
- Bumped the `am_wellness` manifest version.
- Files touched: `models/service_booking.py`, `wizards/wiz_edit_booking.py`, `tests/test_service_booking_roster.py`, `__manifest__.py`.

Why:
- Mobile members who already have 2 wellness bookings in a month should be queued instead of receiving the monthly limit error.

## 2026-06-22 - Restrict roster validation to mobile wellness bookings

Datetime: 2026-06-22 12:04:55 +08

What changed:
- Limited therapist roster availability validation to service bookings marked as mobile app bookings.
- Added regression tests for backend bookings outside roster and mobile bookings without roster slots.
- Bumped the `am_wellness` manifest version.
- Files touched: `models/service_booking.py`, `tests/test_service_booking_roster.py`, `tests/__init__.py`, `__manifest__.py`.

Why:
- Staff-created Odoo bookings should be allowed outside the therapist roster, while mobile API bookings must still require a valid roster slot.

## 2026-06-20 - Allow backend wellness bookings without package-category blocking

## What changed
- Limited the wizard package-category eligibility check to mobile app bookings.
- Kept existing mandatory field, time, booking-window, monthly-limit, and overlap validations unchanged.
- Bumped the `am_wellness` manifest version.

## Why
- Staff should be able to create backend service bookings even when the member has no matching package; the mobile API remains responsible for strict package validation.

## Files touched
- `wizards/wiz_edit_booking.py`
- `__manifest__.py`

## What changed
- Added wellness booking package-category validation to the shared create wizard.
- Introduced a member helper that selects the current valid wellness package and checks whether its linked activities support the requested booking category.
- Added regression tests covering matching, mismatching, multi-activity, no-package, and existing wellness auth flows.

## Why
- Wellness bookings should only be created when the member's current package supports the selected booking category, while still preserving the existing no-package path and the current manual/API booking flow.

## Files touched
- `models/res_partner.py`
- `wizards/wiz_edit_booking.py`
- `tests/__init__.py`
- `tests/test_wellness_package_validation.py`
- `tests/test_wiz_user_booking_authenticate.py`

## Verification
- `python3 -m py_compile` passed for the touched Python files.
- `odoo -c /etc/odoo/odoo.conf -d 230426-amore-test3 --db_host=db --db_port=5432 --db_user=odoo --db_password=odoo --test-enable --stop-after-init -u am_wellness --test-tags am_wellness` passed with `0 failed, 0 error(s)`.

## Remaining risks
- The package selection rule currently uses the current valid package for the booking date and the first package returned by the existing search order.
- The unrelated `staff.commission.line.state` `tracking` warning still appears during module load.
## 2026-07-02 - Allow service booking logs for internal users

Datetime: 2026-07-02 11:15:57 +08

### What changed
- Read service booking log messages with elevated access for the log popup.
- Updated the service package usage-history XPath to an upgrade-safe anchor.
- Bumped the module version from `16.0.0.0.1.4` to `16.0.0.0.1.5`.

### Why
- Non-Settings users should be able to open service booking logs without hitting mail tracking access errors.

### Files touched
- `models/service_booking.py`
- `views/service_package.xml`
- `__manifest__.py`
