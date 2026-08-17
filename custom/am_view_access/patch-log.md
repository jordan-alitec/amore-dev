# Patch Log

## 2026-06-24 - Preserve internal user billing inheritance

Datetime: 2026-06-24 09:09:04 +08

What changed:
- Stopped the legacy internal-user cleanup from removing Billing/Invoicing access.
- Kept the cleanup that removes Sales implied access from Internal User.
- Bumped the `am_view_access` manifest version.
- Files touched: `security/base_user_implied_sale.xml`, `__manifest__.py`.

Why:
- `am_master` now grants Billing/Invoicing to all internal users, and `am_view_access` should not undo that during full module upgrades.

## 2026-05-11 - Refresh workbook access wiring

## What changed
- Updated the workbook-facing access wiring for member, fitness, and wellness checks.
- Kept the capability-group model intact while updating the live permission report.

## Why
- The browser sweep needed the live UI and the documented matrix to match the workbook expectations.

## Files touched
- `views/am_fitness_class_schedule_views.xml`
- `views/am_wellness_therapy_matrix_views.xml`
- `document/permission_test_result.md`
- `__manifest__.py`

## Remaining risks
- If the workbook changes, the checklist and matrix should be regenerated.

## 2026-05-11 - Restrict locker information updates

## What changed
- Added backend locker update checks using the existing `cap_locker_block_update_transfer` capability.
- Wired the locker update capability to Supervisor, Spa / Membership Manager, Branch Manager, Area Manager, and Admin role groups.
- Updated locker form and wizard view access to use the locker capability instead of hard-coded Branch Manager / Wellness Therapist groups.
- Made locker information fields read-only for users without the locker update capability.

## Why
- Locker information updates should only be available to the approved operational roles, and direct RPC/list-edit writes should not bypass UI restrictions.

## Files touched
- `__init__.py`
- `models/__init__.py`
- `models/locker_access.py`
- `security/role_capability_wiring.xml`
- `views/am_locker_access_views.xml`
- `__manifest__.py`

## Remaining risks
- Existing users receive access through role implied groups only after `am_view_access` is upgraded and group implications are refreshed.
- Sale order confirmation/cancellation can still update locker rental dates only when the acting user has the locker update capability.

## 2026-05-19 - Add module visibility groups

## What changed
- Added an `Amore Module Visibility` access group category.
- Added dedicated home-page visibility groups for Fitness, Trainer,
  Wellness, Check-in, Check-in Monitor, CRM, Performance, and Purchase.
- Gated the corresponding top-level menus through those groups while keeping
  admin/system users able to see the menus.

## Why
- Imported employee roles need separate app-tile visibility controls without
  conflating module visibility with deeper business permissions.

## Files touched
- `__manifest__.py`
- `security/capability_groups.xml`
- `views/module_visibility_menu_views.xml`

## Remaining risks
- The groups control whether app menus are visible; model ACLs and view-level
  permissions still determine what users can do after entering a module.

## 2026-05-12 - Allow branch manager service-package expiry actions

## What changed
- Granted Branch Manager access to the service package `Extend` and `Set Expired` header buttons through view-level groups.
- Kept the underlying service package form and business logic unchanged.

## Why
- Branch Managers need to handle service package expiry workflows directly from the service package form.

## Files touched
- `views/am_service_package_access_views.xml`
- `__manifest__.py`

## Remaining risks
- If the service package form buttons are renamed in the base module, this inheritance will need to be updated.

## 2026-04-29 - Add full NRIC view capability

## What changed
- Added a new capability group for viewing full NRIC/FIN values.
- Wired the NRIC update capability to imply the full-NRIC view capability.
- Added an inherited partner form view that shows `nric_full` for users with the new capability and falls back to `nric_short` otherwise.

## Why
- Some users need to see the full NRIC value on the partner form, while most users should continue seeing the masked short version.

## Files touched
- `security/capability_groups.xml`
- `security/role_capability_wiring.xml`
- `views/am_partner_ui_nric_access_views.xml`
- `__manifest__.py`

## Remaining risks
- The full-NRIC display depends on the partner UI field being available and the capability being assigned to the correct roles or users.

## 2026-05-21 - Align member update access with home branch field

Datetime: 2026-05-21 11:43:35 +08

### What changed
- Updated the member update wizard access XPath from `company_id` to `home_branch_code`.

### Why
- The wizard no longer exposes partner `company_id`; the sensitive branch field access rule must target the replacement field.

### Files touched
- `views/am_partner_wiz_member_update_views.xml`
- `__manifest__.py`

## 2026-06-29 - Expand Amore capability-based access wiring

Datetime: 2026-06-29 12:47:11 +08

### What changed
- Added capability groups for sale cancellation, locker rental, commission after month-end, branch change, class schedule actions, and wellness therapy actions.
- Wired role template defaults and implied groups to the expanded capability set.
- Split locker rental from locker block/update/transfer permissions.
- Added capability-based view/backend controls for class schedule buttons, sale commission lock buttons, and wellness therapy order actions.
- Bumped the module version from `16.0.1.0.18` to `16.0.1.0.19`.

### Why
- Amore access setup needs module visibility, roles, and sensitive action permissions to be managed separately and consistently.

### Files touched
- `__manifest__.py`
- `data/default_user_template.xml`
- `models/__init__.py`
- `models/locker_access.py`
- `models/therapy_order_access.py`
- `security/capability_groups.xml`
- `security/role_capability_wiring.xml`
- `views/am_fitness_class_schedule_views.xml`
- `views/am_locker_access_views.xml`
- `views/am_sale_commission_access_views.xml`
- `views/am_wellness_therapy_matrix_views.xml`
## 2026-07-02 - Remove class booking capability gating

Datetime: 2026-07-02 11:15:57 +08

### What changed
- Cleared class booking button group restrictions from class schedule views.
- Removed the class booking capability from default user templates.
- Kept the capability group record for backward-compatible module upgrades.
- Bumped the module version from `16.0.1.0.19` to `16.0.1.0.20`.

### Why
- Every internal user should be able to create class bookings without a dedicated capability group.

### Files touched
- `views/am_fitness_class_schedule_views.xml`
- `data/default_user_template.xml`
- `__manifest__.py`
## 2026-07-03 - Align class booking access view with remove action

Datetime: 2026-07-03 12:22:37 +08

### What changed
- Updated the class booking access inheritance to target the new Remove button.
- Bumped the module version from `16.0.1.0.20` to `16.0.1.0.21`.

### Why
- The access view should no longer reference the hidden legacy Reset button.

### Files touched
- `views/am_fitness_class_booking_views.xml`
- `__manifest__.py`
