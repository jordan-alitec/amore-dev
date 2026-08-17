# Patch Log

## 2026-07-08 - Normalize mobile extension attachment base64

Datetime: 2026-07-08 13:57:35 +08

What changed:
- Added attachment base64 normalization to strip `data:*;base64,` prefixes before file handling.
- Applied the normalization before HEIC/HEIF-to-PNG conversion in mobile package extension uploads.
- Bumped the module version from `16.0.1.0.16` to `16.0.1.0.17`.
- Files touched: `controllers/fitness.py`, `__manifest__.py`.

Why:
- Some mobile clients send attachments as data URIs, which prevented HEIC conversion from running against the real binary payload.

## 2026-07-07 - Add company default journal for standard mobile payments

Datetime: 2026-07-07 12:43:37 +08

What changed:
- Added a company-level Mobile API Default Payment Journal setting for mobile payment processing.
- Updated `/amore/api/sales/process-payment` to support optional `is_custom_payment`, defaulting to `false`.
- Standard mobile payments now use the configured company default journal, while custom payments keep the existing payment-method journal lookup.
- Updated the mobile sale flow doc and Postman collection example for the new request behavior.
- Bumped the module version from `16.0.1.0.15` to `16.0.1.0.16`.

Why:
- Standard mobile sales payments should be deterministic and settings-driven instead of relying on the first available bank/cash journal.

Files touched:
- `controllers/sale.py`
- `models/res_company.py`
- `models/__init__.py`
- `models/res_config_settings.py`
- `views/res_config_settings_views.xml`
- `SALE_PROCESS.md`
- `amore-api-documentation.json`
- `__manifest__.py`

## 2026-06-26 - Return waitlist message for wellness monthly overflow

Datetime: 2026-06-26 15:54:30 +08

What changed:
- Updated `/amore/api/wellness-services/book` to return a clear success message when monthly overflow creates a `waiting_list` booking.
- Kept the response structure and `booking.state` field unchanged.
- Bumped the `am_mobile_api` manifest version.
- Files touched: `controllers/general.py`, `__manifest__.py`.

Why:
- Mobile clients need to distinguish normal wellness booking success from monthly-limit waitlist success.

## 2026-06-24 - Expand member profile address fields

Datetime: 2026-06-24 12:18:46 +08

What changed:
- Added `country_id` and `state_id` to `/amore/api/members/profile` member responses.
- Allowed profile updates to resolve address country/state by `country_name` and `state_name`, in addition to existing ID/code support.
- Cleared stale state values when the address country changes.
- Updated the Postman collection examples for member profile address request and response fields.
- Bumped the `am_mobile_api` manifest version.
- Files touched: `models/res_partner.py`, `amore-api-documentation.json`, `__manifest__.py`.

Why:
- Mobile profile updates need to send and receive full address details, including street, street2, country, state, and related fields.

## 2026-06-22 - Return class type name for member booking API

Datetime: 2026-06-22 13:03:09 +08

What changed:
- Updated `/amore/api/members/booking` so class bookings return the underlying class type name instead of the full class schedule display name.
- Kept the existing response keys and fallback behavior for incomplete class schedule data.
- Files touched: `controllers/member.py`, `__manifest__.py`.

Why:
- Mobile clients need the class name only, not the full schedule display format.

## 2026-06-20 - Require valid wellness package for mobile service booking

Datetime: 2026-06-20 00:00:00 +08

What changed:
- Added a package/category guard to `/amore/api/wellness-services/book` before creating the booking wizard.
- Reused the existing wellness package helper methods on `res.partner`.
- Bumped the `am_mobile_api` manifest version.
- Files touched: `controllers/general.py`, `__manifest__.py`.

Why:
- Backend staff bookings may be created without a package, but mobile service booking must still require a valid wellness package for the requested category/date.

## 2026-06-19 - Round mobile API tax display prices

Datetime: 2026-06-19 18:02:03 +08

What changed:
- Rounded mobile API tax-inclusive product/package display prices to two decimal places.
- Files touched: `controllers/sale.py`, `__manifest__.py`.

Why:
- Mobile clients should receive currency-like display amounts without floating point precision noise.

## 2026-06-19 - Add mobile API pricing company for tax display

Datetime: 2026-06-19 17:33:47 +08

What changed:
- Added a Mobile API Pricing Company setting for tax-inclusive mobile sales price display.
- Filtered mobile product/package display taxes to the product company or configured pricing company instead of computing all company taxes together.
- Files touched: `controllers/sale.py`, `models/res_config_settings.py`, `views/res_config_settings_views.xml`, `__manifest__.py`.

Why:
- Shared products can carry sales taxes for multiple companies, which inflated mobile API display prices when every linked tax was computed together.

## 2026-06-15 - Document mobile app login ownership

Datetime: 2026-06-15 12:31:05 +08

What changed:
- Documented that Odoo member creation returns or creates `res.partner` records only.
- Clarified that app login credentials are owned by the external mobile platform unless a separate credential API is added.
- Files touched: `document/app_login_behavior.md`, `__manifest__.py`.

Why:
- The current implementation does not create portal users, passwords, OTPs, or member-facing mobile credentials.

## 2026-06-14 - Exclude trial packages from mobile extension

Datetime: 2026-06-14 14:41:01 +08

What changed:
- Excluded trial packages from the mobile package-extension allowed package list and create flow.
- Added safe HEIC/HEIF-to-PNG conversion for extension attachments, falling back to raw attachment when conversion is unavailable.
- Files touched: `controllers/fitness.py`, `__manifest__.py`.

Why:
- Trial packages should not be extendable and mobile uploads should remain accepted even when HEIC conversion cannot run.

## 2026-05-25 - Align mobile fitness and PT booking behavior

Datetime: 2026-05-25 12:54:56 +08

### What changed
- Aligned mobile fitness class package validation with backend booking date and branch checks.
- Fixed personal trainer API slot booking to assign the member and mark open slots as booked.
- Normalized PT API datetime parsing to UTC-naive datetimes for Odoo storage.

### Why
- Mobile users with valid packages should be able to book eligible classes and PT sessions consistently with backend rules.

### Files touched
- `controllers/fitness.py`
- `controllers/personal_trainer.py`
- `__manifest__.py`

## 2026-05-21 - Create package extensions without review state

Datetime: 2026-05-21 12:37:03 +08

### What changed
- Updated `/amore/api/package-extension/create` to create mobile requests in `new` state.
- Changed duplicate pending-request checks to use only `new` package extension records.
- Updated package extension technical documentation to remove the obsolete review-stage flow.

### Why
- `package.extension.state` no longer includes `review`, so the mobile API must not create or search for that obsolete state.

### Files touched
- `controllers/fitness.py`
- `__manifest__.py`
- `patch-log.md`
- `documentation/fitness/active-package-technical.md`

## 2026-05-21 - Preserve mobile branch behavior without member company ownership

Datetime: 2026-05-21 11:43:35 +08

### What changed
- Stopped mobile member creation from assigning `company_id` to member partners.
- Updated mobile sales order and package extension branch resolution to use `home_branch_code` or `branch_code`.

### Why
- Member branch ownership should be represented by branch codes, not partner `company_id`, so cross-company stock and picking flows do not fail company consistency checks.

### Files touched
- `models/res_partner.py`
- `controllers/sale.py`
- `controllers/fitness.py`
## Member Profile Update Sync

Datetime: 2026-05-25 17:29:09 +08

What changed:
- Added configurable external profile update API settings.
- Triggered the profile update API after key member profile fields are saved.
- Posted a non-blocking chatter/log warning when the external sync fails.
- Bumped the `am_mobile_api` manifest version.

Why it changed:
- Member profile edits in Odoo need to notify the external mobile platform
  while keeping Odoo saves resilient if that platform is unavailable.

Files touched:
- `models/res_config_settings.py`
- `models/res_partner.py`
- `views/res_config_settings_views.xml`
- `__manifest__.py`

## Employee List Job Position Filter

Datetime: 2026-05-25 13:50:05 +08

What changed:
- Added exact `job_position_id` filtering to `/amore/api/employee_list`.
- Included each employee's job position ID and name in the API response.
- Bumped the `am_mobile_api` manifest version.

Why it changed:
- PT employee sync needs to filter by the selected job position instead of
  returning every staff member in a branch.
- Mobile clients need the actual employee job position in the response to
  verify role syncing correctly.

Files touched:
- `controllers/miscellaneous.py`
- `__manifest__.py`

## 2026-07-02 - Return suspension period for blocked fitness bookings

Datetime: 2026-07-02 09:55:50 +08

What changed:
- Updated `/amore/api/fitness-classes/book` to return the confirmed suspension period when suspension blocks booking.
- Kept the existing generic no-valid-fitness-package error for non-suspension package failures.
- Bumped the module version from `16.0.1.0.14` to `16.0.1.0.15`.

Why it changed:
- Mobile members should receive the actionable suspension period instead of a generic package error.

Files touched:
- `controllers/fitness.py`
- `__manifest__.py`
