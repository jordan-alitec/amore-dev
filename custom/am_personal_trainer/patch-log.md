# Patch Log

## 2026-07-16 - Require a lifecycle owner for PT backdoor check-in

Datetime: 2026-07-16 10:11:17 +08

What changed:
- Replaced the base PT button's direct attendance and package-effect path with
  a terminal delegation hook.
- Let the installed kiosk addon implement that hook through the canonical
  durable check-in lifecycle.
- Kept an explicit user-facing failure when no lifecycle addon is installed.
- Bumped the module version from `16.0.0.0.0.10` to `16.0.0.0.0.11`.

Files touched:
- `models/trainer_booking.py`
- `__manifest__.py`

Why:
- Loaded PT callers must not bypass R1, alerts, request audit, or canonical
  package effects.

## 2026-07-08 - Block PT bookings during fitness suspension

Datetime: 2026-07-08 14:24:48 +08

What changed:
- Added a shared PT package validation helper for trainer bookings.
- Blocked PT booking create/write flows when a required fitness package is unavailable because of an active suspension.
- Returned the same suspension message during PT check-in package validation when fitness access is suspended.
- Bumped the module version from `16.0.0.0.0.8` to `16.0.0.0.0.9`.
- Files touched: `models/trainer_booking.py`, `__manifest__.py`.

Why:
- Fitness suspension should block trainer booking too whenever the PT product requires a fitness package.

## 2026-07-08 - Align PT member conflicts with branch-aware handoff rule

Datetime: 2026-07-08 10:55:27 +08

What changed:
- Updated PT member availability checks to use the shared branch-aware conflict helper.
- Preserved real overlap blocking while allowing same-branch exact handoff and blocking cross-branch handoff.
- Bumped the module version from `16.0.0.0.0.7` to `16.0.0.0.0.8`.
- Files touched: `models/res_partner.py`, `models/trainer_booking.py`, `__manifest__.py`.

Why:
- PT booking needs the same booking-handoff rule as fitness so member availability stays consistent across both modules.

## 2026-07-04 - Refine trainer booking calendar popover and drag rules

Datetime: 2026-07-04 21:49:01 +08

What changed:
- Added `Update` and `Status` actions to the trainer booking calendar popover.
- Added a readonly popup form for trainer booking status viewing.
- Blocked dragging completed and cancelled trainer bookings in both the calendar UI and backend write validation.
- Added trainer day-view roster availability labels and stabilized roster repaint behavior after calendar layout changes.
- Added regression tests for readonly status popup action and drag/move restrictions.
- Files touched: `__manifest__.py`, `models/trainer_booking.py`, `views/trainer_booking_view.xml`, `static/src/js/trainer_common_popover.js`, `static/src/js/trainer_common_renderer.js`, `static/src/xml/trainer_calendar_popover.xml`, `static/src/css/trainer_calendar.css`, `tests/__init__.py`, `tests/test_trainer_booking_calendar_rules.py`.

Why:
- PT calendar interactions needed to match the service booking experience more closely while preserving PT-specific authentication and preventing invalid calendar edits.

## 2026-06-15 - Add trainer booking upcoming filter

Datetime: 2026-06-15 15:17:41 +08

What changed:
- Added an Upcoming search filter to trainer bookings.
- Files touched: `views/trainer_booking_view.xml`, `__manifest__.py`.

Why:
- Partner UI trainer booking shortcuts need a removable default filter that shows future bookings first without hiding historical records permanently.

## 2026-05-25 - Ensure PT check-in creates package usage

Datetime: 2026-05-25 12:54:56 +08

### What changed
- Restored the `open` PT booking state used by mobile/API slot booking.
- Made PT member check-in create package usage when attendance is taken.
- Allowed PT check-in usage creation even when no legacy reservation record exists.

### Why
- PT attendance should consistently consume the eligible PT package.

### Files touched
- `models/trainer_booking.py`
- `__manifest__.py`

## 2026-05-19 - Product PT section XPath compatibility

## What changed
- Updated the product template inheritance XPath for the Personal Training section.
- Anchored the insertion after the existing Fitness section by locating `class_period_type` instead of relying on `group name="fitness_section"`.

## Why
- Some databases still have the parent Fitness group without the newer technical `name` attribute, which caused module upgrade validation to fail.

## Files touched
- `__manifest__.py`
- `views/product_template.xml`

## Remaining risks
- If the parent product view removes `class_period_type`, this inheritance will need a new stable anchor.

## 2026-05-11 - Product PT section and backdoor fitness deduction

## What changed
- Moved `required_fitness_package` into a dedicated `Personal Training` section on the product template package info page.
- Hid the Personal Training section unless product `division` is `pt`.
- Updated employee backdoor PT check-in to reuse the kiosk PT-with-gym helper so required fitness packages are deducted consistently.

## Why
- PT product configuration should be separated from Fitness settings, and employee backdoor check-in should match kiosk behavior when a PT package requires a fitness package.

## Files touched
- `__manifest__.py`
- `models/trainer_booking.py`
- `views/product_template.xml`

## Remaining risks
- Live validation is still recommended with a PT product that requires fitness package and a member with an eligible same-day fitness package usage to confirm no duplicate deduction occurs.

## 2026-05-11 - Complete employee backdoor check-in

## What changed
- Updated `action_employee_backdoor_checkin` so a successful employee-triggered PT member check-in moves the booking from `checked_in` to `complete`.
- Kept the existing shared kiosk check-in/package usage flow unchanged before applying the final employee backdoor status transition.

## Why
- Employee backdoor check-in is used as an operational completion path and should leave the PT booking completed instead of only checked in.

## Files touched
- `__manifest__.py`
- `models/trainer_booking.py`

## Remaining risks
- Live business-flow validation is still recommended for package usage and attendance reporting after backdoor check-in.

## What changed
- Made trainer booking member-availability checks run in the booking company context.
- Preserved availability-exclusion kwargs through the fitness helper chain so cross-module conflicts stay filterable.

## Why
- PT bookings were raising false conflicts even when the member was free because the helper chain could evaluate against the wrong company context.

## Files touched
- `models/trainer_booking.py`
- `models/res_partner.py`

## Verification
- `python3 -m py_compile` passed for the touched Python files.

## Remaining risks
- The helper chain still depends on the correctness of cross-module availability rules in fitness and PT modules.
- Future booking states or new conflict sources will need matching regression tests.

## 2026-07-08 - Disable trainer booking calendar dragging

Datetime: 2026-07-08 14:58:15 +08

### What changed
- Disabled drag, resize, resource move, and selection interactions in the trainer booking calendar renderer.
- Removed the old status-based event drag allowance so trainer bookings are no longer draggable in any state.
- Added the hard drag block in the common FullCalendar options layer used by the PT calendar views.
- Bumped the module version from `16.0.0.0.0.9` to `16.0.0.0.0.10`.

### Why
- Trainer booking entries should stay fixed in calendar mode and must not be moved by dragging.

### Files touched
- `static/src/js/trainer_common_renderer.js`
- `static/src/js/trainer_calendar_renderer.js`
- `__manifest__.py`
