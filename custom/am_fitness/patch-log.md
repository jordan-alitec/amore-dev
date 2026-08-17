# Patch Log

## 2026-07-08 - Respect user branch access for package booking actions

Datetime: 2026-07-08 13:57:35 +08

What changed:
- Added a helper to temporarily extend class booking actions with branch IDs already assigned on `user.company_ids`.
- Applied that helper to fitness package booking cancel and remove actions.
- Bumped the module version from `16.0.1.0.24` to `16.0.1.0.25`.
- Files touched: `models/class_booking.py`, `__manifest__.py`.

Why:
- Branch managers removing or cancelling cross-branch bookings from the package tab should be allowed when the booking branch is already one of their assigned companies.

## 2026-07-08 - Allow same-branch back-to-back class handoff

Datetime: 2026-07-08 10:55:27 +08

What changed:
- Updated fitness member availability to use the shared cross-module conflict helper.
- Relaxed the class overlap counter so same-branch end-to-start handoff is allowed again.
- Kept overlap blocking and cross-branch exact handoff blocking intact.
- Bumped the module version from `16.0.1.0.23` to `16.0.1.0.24`.
- Files touched: `models/partner.py`, `models/class_booking.py`, `__manifest__.py`.

Why:
- The previous exact-handoff rule blocked same-branch back-to-back classes, which was stricter than the intended travel-time-only restriction.

## 2026-07-07 - Backdate first fitness package start to class date

Datetime: 2026-07-07 16:07:04 +08

What changed:
- Added a class-booking helper to stamp a new fitness package start date from the class date before first deduction.
- Applied the same backdated start behavior to both attended and forfeited class flows.
- Added regression tests covering class-driven package start-date behavior.
- Bumped the `am_fitness` manifest version.
- Files touched: `models/class_booking.py`, `tests/__init__.py`, `tests/test_class_booking_package_start_date.py`, `__manifest__.py`.

Why:
- Fitness packages first activated from class attendance should start on the scheduled class date, even when staff update attendance one or more days later.

## 2026-06-20 - Allow branch managers to reset package class bookings

Datetime: 2026-06-20 15:57:00 +08

What changed:
- Added Branch Manager-only `Cancel` and `Reset / Remove` buttons to the fitness package Class Booking tab.
- Reused existing class booking cancel/reset actions so no-show appeals can reverse usage and remove the booking from the package list.
- Bumped the `am_fitness` manifest version.
- Files touched: `views/service_package.xml`, `__manifest__.py`.

Why:
- Branch managers need a quick way from the member package screen to react to no-show appeals and remove/reset the package-linked booking.

## 2026-06-20 - Show cancel button for completed class schedules

Datetime: 2026-06-20 15:05:00 +08

What changed:
- Allowed the class schedule Cancel button to remain visible for completed schedules.
- Kept the existing Branch Manager group restriction.
- Bumped the `am_fitness` manifest version.
- Files touched: `views/class_schedule.xml`, `__manifest__.py`.

Why:
- Completed classes may still need to be cancelled after attendance is done.

## 2026-06-20 - Refresh stored class schedule names on upgrade

Datetime: 2026-06-20 14:33:00 +08

What changed:
- Added an upgrade data hook to recompute stored `class.schedule.name` values.
- Added a model helper to refresh class schedule display names after formatter changes.
- Bumped the `am_fitness` manifest version.
- Files touched: `models/class_schedule.py`, `data/class_schedule_name_recompute.xml`, `__manifest__.py`.

Why:
- `class.schedule.name` is a stored computed field, so existing schedules kept the old display text after the formatter changed unless they were manually recomputed.

## 2026-06-20 - Reformat class schedule display names

Datetime: 2026-06-20 00:00:00 +08

What changed:
- Changed computed class schedule names to use `date || weekday || start time || class type`.
- Bumped the `am_fitness` manifest version.
- Files touched: `models/class_schedule.py`, `__manifest__.py`.

Why:
- Staff requested a compact delimiter-based class schedule name format.

## 2026-06-15 - Restrict class booking buttons by state

Datetime: 2026-06-15 15:17:41 +08

What changed:
- Added an Upcoming search filter for class bookings.
- Removed the completed-state New Booking button from class schedules.
- Added backend guards so New Booking and Instructor Check In only run while the schedule is open for booking.
- Files touched: `models/class_schedule.py`, `views/class_booking.xml`, `views/class_schedule.xml`, `__manifest__.py`.

Why:
- Staff should be able to remove the default upcoming filter to view all bookings, while completed schedules should no longer accept new class bookings or instructor check-ins.

## 2026-06-15 - Enforce fitness package booking validity

Datetime: 2026-06-15 12:31:05 +08

What changed:
- Blocked deduction from a new fitness package while another fitness package is active.
- Kept class booking package validity checks based on the class schedule date.
- Made transferred fitness package expiry calculations inclusive of the start date.
- Files touched: `models/class_booking.py`, `models/service_package.py`, `__manifest__.py`.

Why:
- Members should not use a second fitness package while another is active.
- Fitness package validity should be evaluated against the class date and inclusive package expiry window.

## Class Schedule Booking and Instructor Controls

Datetime: 2026-06-14 14:41:01 +08

What changed:
- Hid the shared Branch field from the class type form and made class selection no-open/no-create on schedules and edit wizard.
- Limited instructor check-in button visibility and backend action use to today or past schedules.
- Changed the edit wizard to write only changed fields so class type edits do not revalidate unchanged instructor fields.
- Moved the Gym Usage menu sequence to 15.
- Files touched: `models/class_schedule.py`, `views/class_schedule.xml`, `views/fitness_class.xml`, `views/gym_usage.xml`, `wizards/wiz_edit_class_schedule.py`, `wizards/wiz_edit_class_schedule.xml`, `wizards/wiz_manual_package_extension.py`, `__manifest__.py`.

Why:
- Class setup is shared across companies, future instructor attendance should be blocked, and branch menu/navigation behavior needed to match operations.

## Class Schedule Display Name Format

Datetime: 2026-06-04 15:39:03 +08

What changed:
- Updated computed class schedule names to show date, weekday, time, and class name in the new order.
- Bumped the `am_fitness` manifest version.

Why it changed:
- Staff requested class schedules to read like `12 May 2026 Tuesday at 9:30am ( Zumba )`.

Files touched:
- `models/class_schedule.py`
- `__manifest__.py`

## 2026-07-15 - Remove the legacy global check-in publisher

Datetime: 2026-07-15 23:36:00 +08

### What changed
- Removed the gym-entry publisher that sent member and branch display data on
  the global `fitness.checkin` bus channel.
- Left monitor invalidation ownership exclusively with kiosk's durable
  `member.checkin` transition.
- Bumped the module version from `16.0.1.0.26` to `16.0.1.0.27`.

### Why
- Every check-in effect must cross the monitor bus boundary only through the
  approved branch channel and exact six-key invalidation payload.

### Files touched
- `models/gym_entry_log.py`
- `__manifest__.py`

## 2026-05-25 - Refine fitness booking and extension flows

Datetime: 2026-05-25 12:54:56 +08

### What changed
- Restricted class schedule instructor fields to employees with instructor jobs.
- Made cancellation-extension package fallback respect booking date, branch, and class period type.
- Clarified package extension and suspension history messages.
- Added class, branch, and local class date/time details to class cancellation extension notes.
- Updated manual extension notes to show the extension period and number of days.

### Why
- Staff need accurate instructor choices and readable package extension history.
- Branch-restricted packages must not be selected for unrelated branch bookings.

### Files touched
- `models/class_schedule.py`
- `models/master_schedule.py`
- `models/package_extension.py`
- `models/package_suspension.py`
- `views/class_schedule.xml`
- `views/master_schedule.xml`
- `wizards/wiz_edit_class_schedule.py`
- `wizards/wiz_edit_class_schedule.xml`
- `wizards/wiz_manual_package_extension.py`
- `__manifest__.py`

## 2026-05-20 - Reorder package class booking columns

## What changed
- Moved `Class Schedule` before `Booking Date Time` in the service package Class Booking tab.
- Kept the rest of the embedded class booking list unchanged.
- Bumped the module version for deployment tracking.

## Why
- Users need the class schedule details to appear first when reviewing package class bookings.

## Files touched
- `views/service_package.xml`
- `__manifest__.py`

## Remaining risks
- Existing optional column preferences may need users to refresh/reset list columns if their browser has saved a custom order.

## 2026-05-19 - Allow completed class walk-in booking

## What changed
- Added a completed-state `New Booking` button for Branch Managers on class schedules.
- Centralized member show-up handling so completed class schedules mark bookings as attended immediately.
- Reused the existing attended flow so service package usage is deducted when needed.
- Updated staff-authenticated show-up to call the same helper.

## Why
- Branch Managers need to add late/walk-in bookings after a class is completed, and those members should consume package usage immediately instead of staying in `show_up`.

## Files touched
- `__manifest__.py`
- `models/class_booking.py`
- `views/class_schedule.xml`
- `wizards/wiz_company_staff_authenticate.py`

## Remaining risks
- The completed-state booking button is limited to Branch Manager; other operational roles would need explicit approval before widening access.

## 2026-05-19 - Class booking branch visibility split

## What changed
- Removed the `class.booking` global company record rule from module data.
- Added an upgrade-safe rule deactivation for existing databases where the old noupdate rule already exists.
- Kept the Class Booking menu filtered to the selected active company.
- Removed the active environment company filter from class-booking member availability checks.
- Bumped the module version for deployment tracking.

## Why
- Package and member drill-downs need to show class bookings across branches, while the main Class Booking menu should still open on the selected branch.

## Files touched
- `security/master_schedule_security.xml`
- `views/class_booking.xml`
- `models/partner.py`
- `__manifest__.py`

## Remaining risks
- Direct access to `class.booking` can now show cross-branch records permitted by ACLs and other rules; the selected-branch restriction is intentionally applied at the menu/action layer.

## 2026-05-19 - Package suspension create date display

## What changed
- Replaced the editable package suspension `Date` view field with readonly `Create Date`.
- Updated both the package suspension list and form views to display `create_date`.
- Bumped the module version for deployment tracking.

## Why
- Users should not manually change the package suspension record date; the system create timestamp is the correct audit value to display.

## Files touched
- `views/package_suspension.xml`
- `__manifest__.py`

## Remaining risks
- Existing backend `document_date` values are preserved but no longer shown in this view.

## 2026-05-11 - Align fitness role visibility

## What changed
- Limited instructor check-in to the branch and area manager roles.
- Kept sales-role access to class booking and show-up actions intact.

## Why
- Live browser testing exposed workbook mismatches in the fitness schedule and booking flows.

## Files touched
- `views/class_schedule.xml`
- `views/class_booking.xml`
- `__manifest__.py`

## Remaining risks
- Some rows are still state-dependent and need the right sample record to confirm via browser click.

## 2026-05-12 - Align class schedule button visibility

## What changed
- Kept New Booking limited to registration state.
- Limited Instructor Check In to Branch Manager and Area Manager.
- Hid Reset again on the class schedule form.
- Added Sales to the Show Up button access on booking lists.

## Why
- The class schedule form should match the requested operational access pattern for booking and instructor check-in actions.

## Files touched
- `views/class_schedule.xml`
- `__manifest__.py`

## Remaining risks
- If class booking states or role wiring change again, the schedule button visibility should be rechecked in the browser.

## 2026-05-12 - Finalize class booking cancellation flow

## What changed
- Marked the class booking as cancelled after the related package usage is removed.
- Kept the existing package-extension and class-schedule view adjustments intact.

## Why
- The booking state should reflect that the cancellation has completed once the package usage is cleared.

## Files touched
- `models/class_booking.py`

## Remaining risks
- Any downstream workflow that expects the previous booking state after cancellation should be rechecked.

## 2026-05-12 - Update class schedule button states

## What changed
- Allowed New Booking from completed class schedules.
- Exposed Reset without hiding the button completely.
- Added attended-state handling to the class schedule cancel/reset button rules.

## Why
- The class schedule form needs to match the requested operational state behavior for booking and reset actions.

## Files touched
- `views/class_schedule.xml`
- `__manifest__.py`

## Remaining risks
- Any downstream workflow that assumes the old booking or cancel/reset button state rules may need a follow-up check.

## 2026-05-12 - Refine fitness package extension warning

## What changed
- Kept the fitness package extension testing action and overlapping warning banner in the form.
- Tightened the banner visibility so it only appears when overlapping packages are actually present.

## Why
- The fitness extension form should surface the overlap warning only when there is something actionable to review.

## Files touched
- `views/package_extension.xml`
- `__manifest__.py`

## Remaining risks
- Overlap detection still depends on the accuracy of the package search logic in the model layer.

## What changed
- Updated class booking member-availability checks to evaluate in the class schedule company context.
- Preserved member-availability kwargs through the fitness helper chain.

## Why
- Cross-module availability checks should evaluate within the booking/company being created, not the ambient session company, to avoid false conflicts.

## Files touched
- `models/class_booking.py`
- `models/partner.py`

## Verification
- `python3 -m py_compile` passed for the touched Python files.

## Remaining risks
- The booking rules still depend on the correctness of other modules' overlapping-record logic.
- More multi-company booking tests may still be needed for edge cases.

## 2026-05-19 - Correct suspension full-month billing

## What changed
- Added a shared package suspension billing-month helper on sale orders.
- Treat exact calendar-month suspension periods as their calendar month count.
- Kept partial-period suspension billing on the existing 30-day round-up behavior.
- Bumped the module version for deployment tracking.

## Why
- A full calendar month such as 01/07/2026 to 31/07/2026 should bill as one month, not two, even though it has 31 days.

## Files touched
- `models/sale_suspension_upgrade.py`
- `__manifest__.py`

## Remaining risks
- Partial periods continue using the prior 30-day rounding behavior except for exact full calendar-month ranges.

## 2026-04-28 - Package Usage Source Display

## What changed
- Added a computed `fitness_usage_source` display field on `package.usage`.
- Exposed the field in package usage tree and form views.

## Why
- The same daily `package.usage` can be linked from both `gym.usage` and `class.booking`, which made the Package Usage screen confusing.
- Staff now see whether a usage came from `Fitness Class`, `Gym Check-In`, `Personal Training`, or `Manual / Other`.

## Files touched
- `models/package_usage.py`
- `views/package_usage.xml`

## Verification
- `python3 -m py_compile` passed for the touched Python files.
- `odoo-dev 16 amore am_fitness 230426-amore-test3` loaded successfully.
- Full `am_unit_test` run passed with `0 failed, 0 error(s)` across 67 post-tests.

## Remaining risks
- The source field is computed from linked records and is display-only; it does not preserve a stored audit trail if links are later removed.

## 2026-04-29 - Booking Date Range Validation

## What changed
- Updated fitness class booking validation to use the selected booking date in Singapore time when checking package eligibility.
- Removed the old count-based blocking from the shared package-validity helper so multiple bookings can still be created on the same valid day.
- Kept package validity constrained to the package date range, branch, and peak-period rules.

## Why
- A one-day package should allow multiple bookings on that same valid day, but must still block bookings outside the package validity window.

## Files touched
- `models/partner.py`
- `models/class_booking.py`
- `models/class_schedule.py`

## Verification
- `odoo-dev 16 amore am_fitness 230426-amore-test3` loaded successfully.
- `git diff --check` passed for the touched files.

## Remaining risks
- The booking flow still depends on the correctness of overlapping-booking checks in the surrounding fitness module.

## 2026-04-29 - Split member booking smart buttons

## What changed
- Added separate member booking stat buttons for Wellness Bookings and Fitness Class Bookings.
- Added partner helper methods and counts to open `service.booking` and `class.booking` records independently.
- Added a small fitness asset rule to hide the legacy mixed booking button on the member form.

## Why
- The member form was exposing a mixed booking entry point, which made it hard to distinguish wellness bookings from fitness class bookings.
- Users need separate booking views so each smart button opens only the relevant booking model.

## Files touched
- `models/partner.py`
- `views/res_partner.xml`
- `__manifest__.py`
- `static/src/scss/partner_booking_buttons.scss`

## Remaining risks
- The legacy mixed booking button is hidden through CSS on the partner form, so it still exists in the DOM if the asset bundle is not loaded.
- Counts are currently unfiltered by booking state; they reflect all linked records in each booking model.

## 2026-04-29 - Member form typography bump

## What changed
- Increased the font size for `.o_form_label`, `.o_wrap_input`, and `.o_list_table` on the member form UI.

## Why
- The member form needed larger, easier-to-read typography for labels, inputs, and list rows.

## Files touched
- `static/src/scss/partner_booking_buttons.scss`

## Remaining risks
- The typography rule is scoped to the member form wrapper and relies on the fitness backend asset bundle being loaded.

## 2026-05-21 - Allow adjacent class bookings

Datetime: 2026-05-21 11:43:35 +08

### What changed
- Updated class booking overlap detection to use exclusive time boundaries.
- Back-to-back class bookings now remain valid when one booking ends exactly as the next starts.

### Why
- Adjacent class bookings such as 09:30-10:30 and 10:30-11:30 should not be treated as overlapping.

### Files touched
- `models/class_booking.py`
- `__manifest__.py`

## 2026-05-21 - Prioritize class schedule in package bookings

Datetime: 2026-05-21 12:07:08 +08

### What changed
- Moved the Class Schedule column before the Booking Date Time column in the service package class booking list.

### Why
- Staff need to see the class schedule first when reviewing package class bookings.

### Files touched
- `views/service_package.xml`
- `__manifest__.py`

## 2026-06-29 - Gate class schedule booking actions by capability

Datetime: 2026-06-29 12:47:11 +08

### What changed
- Replaced hardcoded class schedule edit checks with the centralized class schedule edit capability.
- Added a server-side class schedule booking capability check before opening the new booking flow.
- Bumped the module version from `16.0.1.0.17` to `16.0.1.0.18`.

### Why
- Class schedule booking and edit access now follow the Amore access-rights matrix instead of role names embedded in the fitness module.

### Files touched
- `models/class_schedule.py`
- `__manifest__.py`

## 2026-07-02 - Show suspension period when class booking is blocked

Datetime: 2026-07-02 09:55:50 +08

### What changed
- Added shared member helpers to find a confirmed fitness suspension covering a booking date.
- Updated class schedule and class booking validations to show the blocking suspension period.
- Bumped the module version from `16.0.1.0.18` to `16.0.1.0.19`.

### Why
- Staff should see the suspension period instead of a generic no-package message when suspension blocks a class booking.

### Files touched
- `models/partner.py`
- `models/class_schedule.py`
- `models/class_booking.py`
- `__manifest__.py`

## 2026-07-02 - Block second fitness package during booking

Datetime: 2026-07-02 10:21:46 +08

### What changed
- Updated fitness package eligibility so `new` fitness packages are ignored when the member already has an active `valid` or `extended` fitness package.
- Bumped the module version from `16.0.1.0.19` to `16.0.1.0.20`.

### Why
- Members should not be able to book using a second all-outlet/new fitness package while already holding an active fitness package.

### Files touched
- `models/partner.py`
- `__manifest__.py`
## 2026-07-02 - Allow all internal users to book classes

Datetime: 2026-07-02 11:15:57 +08

### What changed
- Removed the server-side dependency on `am_view_access.cap_class_schedule_book` for class booking.
- Bumped the module version from `16.0.1.0.20` to `16.0.1.0.21`.

### Why
- Class booking should no longer require the dedicated class schedule booking capability.

### Files touched
- `models/class_schedule.py`
- `__manifest__.py`
## 2026-07-03 - Replace class booking reset with remove

Datetime: 2026-07-03 12:22:37 +08

### What changed
- Added a Branch Manager-only class booking Remove action.
- Removed visible class booking Reset buttons from the form, schedule lists, and package booking list.
- Made Remove delete linked member check-ins and unshared package usage before deleting the booking.
- Bumped the module version from `16.0.1.0.21` to `16.0.1.0.22`.

### Why
- Cancel should only update the booking status, while Remove should permanently clean up the booking and related usage/attendance records.

### Files touched
- `models/class_booking.py`
- `views/class_booking.xml`
- `views/class_schedule.xml`
- `views/service_package.xml`
- `__manifest__.py`

## 2026-07-08 - Disable class schedule calendar dragging

Datetime: 2026-07-08 14:58:15 +08

### What changed
- Disabled drag, resize, resource move, and selection interactions in the class schedule calendar renderer.
- Added the hard drag block in the common FullCalendar options layer used by the custom class schedule view.
- Bumped the module version from `16.0.1.0.25` to `16.0.1.0.26`.

### Why
- Class schedule entries should stay view-only in calendar mode and must not be moved by dragging.

### Files touched
- `static/src/views/calendar/calendar_common/class_schedule_common_renderer.js`
- `static/src/views/calendar/class_schedule_renderer.js`
- `__manifest__.py`
## 2026-07-16 - Preserve check-in audits when bookings are removed

Datetime: 2026-07-16 01:40:08 +08

### What changed
- Removed the booking-removal path that attempted to delete permanent member
  check-in audit records.
- Bumped the module version from `16.0.1.0.27` to `16.0.1.0.28`.

### Why
- Completed bookings must detach cleanly while their check-ins, alerts, and
  transition history remain available for audit.

### Files touched
- `models/class_booking.py`
- `__manifest__.py`
## 2026-07-16 - Remove member identity from fitness eligibility logs

Datetime: 2026-07-16 01:58:15 +08

### What changed
- Replaced member/date-bearing eligibility messages with stable outcome logs.
- Bumped the module version from `16.0.1.0.28` to `16.0.1.0.29`.

### Why
- Kiosk workflow logs must not expose member identity through dependency code.

### Files touched
- `models/partner.py`
- `__manifest__.py`
