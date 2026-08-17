# Patch Log

## 2026-06-15 - Make booking shortcuts removable

Datetime: 2026-06-15 15:17:41 +08

What changed:
- Changed Wellness, Fitness, and Personal Trainer booking shortcuts to keep only the partner restriction in the action domain.
- Applied default upcoming/current search filters through action context so users can remove the filter to see all bookings.
- Files touched: `models/res_partner.py`, `__manifest__.py`.

Why:
- Partner booking shortcuts should open upcoming bookings by default without preventing staff from viewing historical bookings.

## 2026-06-14 - Add upcoming booking shortcuts

Datetime: 2026-06-14 14:41:01 +08

What changed:
- Added partner smart-button support for Personal Trainer bookings.
- Updated wellness, fitness, and trainer booking smart buttons to open upcoming bookings by default.
- Added the `am_personal_trainer` module dependency.
- Files touched: `models/res_partner.py`, `views/partner_view.xml`, `__manifest__.py`.

Why:
- Front desk users need quick access to each member's upcoming booking records without old bookings cluttering the default view.

## 2026-05-11 - Tighten member action visibility

## Partner UI Orders Action Dependency

Datetime: 2026-06-04 15:31:53 +08

What changed:
- Added `am_partner_summary` as an explicit dependency of `am_partner_ui`.
- Bumped the `am_partner_ui` manifest version.

Why it changed:
- The Partner UI Orders button calls `action_view_sale_order`, and the custom safe implementation is provided by `am_partner_summary`.
- Loading that dependency prevents non-admin users from falling back to the standard sale action that reads `ir.actions.act_window`.

Files touched:
- `__manifest__.py`

## What changed
- Restricted member create, update, and full-NRIC actions behind the intended capability groups.
- Kept the existing member form layout and workflows unchanged.

## Why
- Live browser permission checks showed member actions were too broadly visible for some roles.

## Files touched
- `views/partner_view.xml`
- `__manifest__.py`

## Remaining risks
- Any later capability-group changes should be rechecked against the workbook matrix.

## Partner UI Booking Button Counts

Datetime: 2026-05-25 18:13:58 +08

What changed:
- Updated Wellness and Fitness booking buttons to show inline count labels.
- Replaced stacked `statinfo` rendering with package-style text:
  `Bookings (n)` and `Class Bookings (n)`.
- Bumped the `am_partner_ui` manifest version.

Why it changed:
- Booking smart buttons should follow the same visual count pattern as package
  buttons without repeating the section name inside the button label.

Files touched:
- `views/partner_view.xml`
- `__manifest__.py`

## 2026-05-05 - Add Friends and Family to Partner UI

## What changed
- Displayed the existing `shared_partner_ids` Friends & Family field on the Partner UI member form.
- Added Friends & Family selection to the Update Member wizard.
- Restricted Friends & Family selection and saving to the package definition/admin role gate.

## Why
- Package sharing already uses the member's Friends & Family list, but Partner UI did not expose the list for package-definition users to maintain it.

## Files touched
- `views/partner_view.xml`
- `wizard/wiz_member_update.py`
- `wizard/wiz_member_update_view.xml`

## Remaining risks
- Browser role checks should confirm the field is visible/editable for package-definition users and hidden for ordinary users.

## 2026-04-29 - Introducer display label

## What changed
- Added a computed introducer display field on the member form that shows the introducer as `Name ( membership )`.
- Displayed the new field in the partner UI below the Introducer selector.

## Why
- Staff need a clearer introducer label than the raw partner selector alone.

## Files touched
- `models/res_partner.py`
- `views/partner_view.xml`

## Remaining risks
- The display field is read-only and reflects the current introducer record; if the introducer's name or membership changes, the display updates accordingly.

## 2026-04-29 - Split NRIC display by capability

## What changed
- Added a computed `nric_full` field on the partner model so the partner form can show a full NRIC value when permitted.
- Updated the partner UI to show `nric_full` for users with the full-NRIC capability and `nric_short` for everyone else.

## Why
- The partner form needed to expose full NRIC only to users who are explicitly allowed to view it, while keeping the short masked value as the default.

## Files touched
- `models/res_partner.py`

## Remaining risks
- The partner UI change depends on the view inheritance from `am_view_access`; if that module is disabled, the form will continue to show the default short NRIC presentation.
## 2026-07-02 - Move partner address under personal information

Datetime: 2026-07-02 11:15:57 +08

### What changed
- Moved the partner address block to appear after Country of Citizenship.
- Bumped the module version from `1.5` to `1.6`.

### Why
- The member form should present address information in the requested personal-information sequence.

### Files touched
- `views/partner_view.xml`
- `__manifest__.py`
