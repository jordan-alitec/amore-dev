# Patch Log

## 2026-07-04 - Auto-start dormant fitness packages and ignore zero-price trials

Datetime: 2026-07-04 13:58:54 +08

What changed:
- Added a daily cron to auto-start the oldest new fitness package after one calendar month without active fitness coverage.
- Tightened active-package detection to treat same-day valid or extended fitness packages as active coverage.
- Updated trial-package validation so only priced existing packages block paid trial claims.
- Persisted package amount fields when trial claims create service or credit packages directly.
- Added regression tests for fitness auto-start and zero-price trial eligibility.
- Bumped the `am_operation` manifest version.
- Files touched: `data/ir_cron.xml`, `models/service_package.py`, `models/product.py`, `tests/__init__.py`, `tests/test_service_package_auto_kick_start.py`, `tests/test_trial_package_claim.py`, `__manifest__.py`.

Why:
- Fitness packages should not stay dormant indefinitely after a member loses coverage, and zero-price packages should not block later priced-trial eligibility.

## 2026-06-30 - Preserve Sales Consultant implied groups

Datetime: 2026-06-30 22:05:43 +08

What changed:
- Changed the Sales Consultant group implied groups update to additive commands.
- Bumped the `am_operation` manifest version.
- Files touched: `security/amore_group.xml`, `__manifest__.py`.

Why:
- Sales Consultant should retain required base access without replacing other implied group links added by access hierarchy updates.

## 2026-06-20 - Prevent wellness roster repaint flicker

Datetime: 2026-06-20 16:49:00 +08

What changed:
- Stopped clearing all roster background blocks during sidebar-triggered repaint passes.
- Preserved existing therapist background blocks and only removed stale columns that are no longer visible.
- Bumped the `am_operation` manifest version.
- Files touched: `static/src/js/service_calendar_renderer.js`, `__manifest__.py`.

Why:
- The forced repaint fixed stale alignment, but clearing and rebuilding the backgrounds several times made available white slots visibly blink grey before returning to normal.

## 2026-06-20 - Force roster repaint from wellness sidebar toggle

Datetime: 2026-06-20 16:36:00 +08

What changed:
- Dispatched a custom roster refresh event whenever the calendar sidebar is toggled.
- Cleared stale roster background blocks and forced several post-toggle repaint passes from the calendar renderer.
- Bumped the `am_operation` manifest version.
- Files touched: `static/src/js/custom_calendar_controller.js`, `static/src/js/service_calendar_renderer.js`, `__manifest__.py`.

Why:
- Generic resize handling was not enough in dense booking layouts. The sidebar toggle now explicitly regenerates the custom roster background painting after the layout settles.

## 2026-06-20 - Repaint wellness roster blocks after dense booking layout

Datetime: 2026-06-20 16:24:00 +08

What changed:
- Added a post-layout repaint scheduler for service booking roster availability blocks.
- Repainted the roster overlay after multiple animation-frame/delayed passes so dense booking layouts use stable FullCalendar column widths.
- Bumped the `am_operation` manifest version.
- Files touched: `static/src/js/service_calendar_renderer.js`, `__manifest__.py`.

Why:
- With many bookings, FullCalendar can finish resource column/event layout after the custom roster overlay is first measured. Opening browser devtools forced a resize/reflow, which made the overlay align again.

## 2026-06-20 - Block expiring packages before activation

Datetime: 2026-06-20 15:47:00 +08

What changed:
- Blocked service packages from being set to Expired when they have no start date or expiry date.
- Added a regression test to prevent not-started packages from being expired.
- Bumped the `am_operation` manifest version.
- Files touched: `models/service_package.py`, `tests/test_service_package_expiry.py`, `tests/__init__.py`, `__manifest__.py`.

Why:
- Not-started packages can have blank expiry dates. Allowing those packages to expire created records with `state = expired` but no expiry date.

## 2026-06-20 - Realign wellness calendar roster blocks after sidebar toggle

Datetime: 2026-06-20 15:18:00 +08

What changed:
- Recomputed roster background column offsets and widths when the service booking calendar resizes.
- Added a resize observer for the calendar/container so sidebar toggle changes restyle the roster overlay.
- Dispatched calendar resize events after the sidebar toggle so FullCalendar recalculates the day grid width.
- Reset existing roster background blocks before reapplying white availability slots.
- Cleared stale roster overlay nodes before repainting so collapsed sidebar layouts do not leave grey blocks over the last therapist column.
- Recalculated roster block positions using viewport-relative measurements instead of stale table offsets.
- Bumped the `am_operation` manifest version.
- Files touched: `static/src/js/service_calendar_renderer.js`, `static/src/js/custom_calendar_controller.js`, `__manifest__.py`.

Why:
- Sidebar toggle changes the FullCalendar column width, but the custom roster overlay kept stale absolute pixel offsets.

## 2026-06-20 - Repair missing package expiry on activation

Datetime: 2026-06-20 14:49:00 +08

What changed:
- Made service package activation fall back to the product duration when the copied package `origin_duration` is missing.
- Added an upgrade repair hook to fill missing expiry dates for already-active packages that have a start date and product duration.
- Bumped the `am_operation` manifest version.
- Files touched: `models/service_package.py`, `data/service_package_missing_expiry_repair.xml`, `__manifest__.py`.

Why:
- Some packages were activated by class attendance with a `start_date` but no `expiry_date` because `origin_duration` was blank on the package even though the product had a valid duration.

## 2026-06-20 - Clean package usage and combined package views

Datetime: 2026-06-20 00:00:00 +08

What changed:
- Removed Branch Code from the Credit Package Usage History tree.
- Renamed combined package product columns to Package Description and Package Code.
- Displayed Original and Remaining quantities without decimal places in the combined package tree.
- Bumped the `am_operation` manifest version.
- Files touched: `views/credit_package.xml`, `views/combined_package_view.xml`, `__manifest__.py`.

Why:
- Package views should use user-facing package labels and cleaner whole-number quantity display.

## 2026-06-20 - Limit package extension buttons to branch managers

Datetime: 2026-06-20 00:00:00 +08

What changed:
- Made the Service Package and Credit Package `Extend` buttons visible to `am_master.group_branch_manager`.
- Bumped the `am_operation` manifest version.
- Files touched: `views/service_package.xml`, `views/credit_package.xml`, `__manifest__.py`.

Why:
- Only Branch Manager, Area Manager, and Admin users should be able to initiate package extension from the package forms.

## 2026-06-15 - Deduplicate wellness calendar header availability ranges

Datetime: 2026-06-15 18:10:47 +08

## What changed
- Deduplicated identical availability time labels shown below therapist names in the wellness service booking day calendar.
- Preserved display of genuinely different split-shift ranges.

## Why
- Duplicate availability rows can be returned for the same therapist/day/time range, but the header should show each range only once.

## Files touched
- `static/src/js/service_calendar_renderer.js`
- `__manifest__.py`

## 2026-06-15 - Show wellness availability as white slots

Datetime: 2026-06-15 13:58:37 +08

What changed:
- Changed service booking calendar roster availability slots to render with a white background.
- Removed the green top and bottom borders from available roster background blocks.
- Files touched: `static/src/js/service_calendar_renderer.js`, `__manifest__.py`.

Why:
- Wellness availability should appear as clean white calendar space while still being driven by roster availability data.

## 2026-06-15 - Show therapist availability in wellness day calendar headers

Datetime: 2026-06-15 16:42:55 +08

## What changed
- Added roster availability time ranges below therapist names in the wellness service booking day calendar.
- Reused the existing `employee.calendar.available.get_available_slots` response used for availability slot coloring.
- Added compact header styling for the availability time label.

## Why
- Front desk users need to see each therapist's available working time directly under the therapist name in day view.

## Files touched
- `static/src/js/service_calendar_renderer.js`
- `static/src/css/custom_calendar.css`
- `__manifest__.py`

## 2026-06-15 - Stabilize fitness package activation and reset

Datetime: 2026-06-15 12:31:05 +08

What changed:
- Recalculated service package expiry from start date and duration during validation.
- Blocked validating a fitness package when another active fitness package exists for the member.
- Reset fitness package dates and state when the only used deduction is cancelled.
- Displayed Timesoft roster availability as non-clickable background blocks in the service booking calendar.
- Files touched: `models/service_package.py`, `models/package_usage.py`, `static/src/js/service_calendar_renderer.js`, `__manifest__.py`.

Why:
- Package expiry should be inclusive and consistent for future activations.
- Cancelling the first and only usage should return the package to a clean unstarted state.
- Spa calendar users need roster visibility without changing booking validation behavior.

## 2026-06-14 - Block trial package extension

Datetime: 2026-06-14 14:41:01 +08

What changed:
- Prevented trial service packages from being extended through backend package extension logic.
- Updated package extension form domains to exclude trial packages.
- Files touched: `models/package_extension.py`, `models/service_package.py`, `views/package_extension.xml`, `__manifest__.py`.

Why:
- Trial packages are not eligible for extension from backend or mobile flows.

## 2026-05-25 - Clarify package extension history

Datetime: 2026-05-25 12:54:56 +08

### What changed
- Added computed `Days` to service and credit package extension history records.
- Displayed the new `Days` column in service and credit package extension history tabs.

### Why
- Staff need clear extension durations and less reliance on reading old/new expiry date differences manually.

### Files touched
- `models/package_extension.py`
- `views/service_package.xml`
- `views/credit_package.xml`
- `__manifest__.py`

## 2026-05-19 - Package extension request date default

## What changed
- Changed `package.extension.request_date` to use a callable context-aware default.

## Why
- The previous `fields.Date.today()` call was evaluated during registry load, which could freeze new package extension request dates on the server load date.

## Files touched
- `__manifest__.py`
- `models/package_extension.py`

## Remaining risks
- Existing package extension records with an already incorrect request date are not automatically corrected.

## 2026-05-19 - Service package display and inclusive expiry

## What changed
- Added a richer `service.package` display label for Many2one fields.
- Included package ID, product code, start date, and expiry date in package names.
- Corrected service package validation expiry calculation to apply the full duration and subtract one day for inclusive validity.

## Why
- Package selectors were showing only numeric IDs, making it difficult to identify the package.
- One-year service packages configured with monthly duration were expiring one month short because the code subtracted one duration unit before applying the unit.

## Files touched
- `__manifest__.py`
- `models/service_package.py`

## Remaining risks
- Existing packages already saved with the old wrong expiry date are not automatically corrected by this code change.

## 2026-05-12 - Use local date for package extension requests

## What changed
- Switched the package extension request date default to `fields.Date.context_today(self)`.
- Kept the package-extension form and package display naming changes intact.

## Why
- Package extension requests should default to the current date in the active user context, not the server-side current date helper.

## Files touched
- `models/package_extension.py`

## Remaining risks
- If package-extension request handling later becomes timezone-sensitive in a different way, this default should be rechecked.

## 2026-05-12 - Format service package display names

## What changed
- Replaced the default service package display label with a package-centric format that includes the package ID, product code, and date range.
- Kept the underlying package record structure unchanged.

## Why
- Staff need service packages to be identifiable at a glance in many2one fields, logs, and related package references.

## Files touched
- `models/service_package.py`
- `__manifest__.py`

## Remaining risks
- Any future change to package date semantics should keep the start/end label logic aligned with the business meaning of `extended_date` versus `expiry_date`.

## 2026-05-12 - Relax package extension package selection

## What changed
- Removed the expired-state filter from the service package selector on the package extension form.
- Kept the package extension form structure and state-based readonly behavior intact.

## Why
- The service package selector needs to follow the partner context without over-restricting the available packages.

## Files touched
- `views/package_extension.xml`
- `__manifest__.py`

## Remaining risks
- Package selection still depends on the partner relationship being correct on the underlying service package records.

## 2026-05-05 - Remove quotations at midnight

## What changed
- Changed the daily unpaid sale order scheduler into a quotation removal scheduler.
- Set the scheduler to run daily at midnight.
- Changed the scheduled method to delete draft/sent quotations instead of cancelling them.
- Kept quotations with non-cancelled customer invoices untouched.

## Why
- Staff need the midnight scheduler to clear quotations instead of leaving cancelled quotation records behind.

## Files touched
- `data/ir_cron.xml`
- `models/sale.py`

## Remaining risks
- Deleting quotations is irreversible; browser or staging checks should confirm the business team expects all draft/sent quotations without invoices to be removed.

## 2026-05-05 - Stabilize service booking calendar therapist columns

## What changed
- Added a service-specific calendar model for `service.booking`.
- Registered the service calendar to use the new model.
- Kept the x-axis therapist columns based on `hr.employee.get_therapist_list()`.
- Stopped service booking calendar columns from being expanded by broad prefetched booking records.

## Why
- Changing day in the service booking calendar could show additional therapist columns because the shared calendar-column logic merged current-company therapists with therapist IDs from prefetched records outside the visible day.

## Files touched
- `static/src/js/service_calendar.js`
- `static/src/js/service_calendar_model.js`

## Remaining risks
- Manual browser verification is still recommended to confirm the day calendar columns stay stable while navigating dates.
## 2026-07-16 - Sanitize package operation logs

Datetime: 2026-07-16 01:58:15 +08

What changed:
- Removed partner/package IDs and raw exception text from package maintenance
  logs while retaining stable outcome, count, and exception-class context.
- Bumped the module version from `16.0.0.0.0.30` to `16.0.0.0.0.31`.

Why it changed:
- Package operations execute within the kiosk workflow dependency boundary and
  must follow the same privacy contract.

Files touched:
- `models/service_package.py`
- `__manifest__.py`
