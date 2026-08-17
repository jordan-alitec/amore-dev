# Patch Log

## 2026-07-08 - Refine cross-branch booking conflict detection

Datetime: 2026-07-08 10:55:27 +08

What changed:
- Added a shared member activity conflict helper that distinguishes true overlap from exact back-to-back handoff.
- Kept exact handoff blocked only when the conflicting booking belongs to a different branch.
- Added a clearer branch-aware conflict message that shows the blocking booking end time.
- Bumped the module version from `16.0.0.0.0.9` to `16.0.0.0.0.10`.
- Files touched: `models/member.py`, `__manifest__.py`.

Why:
- Back-to-back bookings in the same branch should stay allowed, while cross-branch handoff should remain blocked because of travel time.

## 2026-07-04 - Exclude zero-price packages from member status

Datetime: 2026-07-04 13:58:54 +08

What changed:
- Updated member classification so `is_member` only counts priced service and credit packages with stored package amounts above zero.
- Added regression tests covering zero-price, priced, and shared package membership behavior.
- Bumped the `am_master` manifest version.
- Files touched: `models/member.py`, `tests/__init__.py`, `tests/test_member_status.py`, `__manifest__.py`.

Why:
- Zero-price packages should not make a partner count as a member, while priced packages should continue to drive member-only UI and logic.

## 2026-06-30 - Add employee user creation and role hierarchy

Datetime: 2026-06-30 22:05:43 +08

What changed:
- Added an Amore Administrator-only `Create / View User` flow on employees.
- Added job-position user templates so employee users can be copied from inactive templates.
- Renamed the Customer Service group label to `Amore Front Desk`.
- Rewired Amore role inheritance from Front Desk up through Administrator.
- Bumped the `am_master` manifest version.
- Files touched: `models/employee.py`, `models/hr_job.py`, `security/amore_access.xml`, `security/amore_roles.xml`, `views/hr_employee.xml`, `views/hr_job.xml`, `__manifest__.py`.

Why:
- Administrators need a controlled way to create users from employee records, and role selection should automatically inherit lower operational roles.

## 2026-06-24 - Let internal users inherit billing access

Datetime: 2026-06-24 09:09:04 +08

What changed:
- Added Billing/Invoicing as an implied group of Internal User.
- Removed the inverse Billing-to-Internal implied group first to avoid a circular group inheritance.
- Bumped the `am_master` manifest version.
- Files touched: `security/base_user_billing_group.xml`, `__manifest__.py`.

Why:
- Internal users need the standard Odoo Billing group for Amore invoicing-related access paths.

## 2026-06-22 - Allow internal users to read message tracking values

Datetime: 2026-06-22 11:55:20 +08

What changed:
- Extended `mail.message.tracking_value_ids` so internal users can access tracking values.
- Kept the field type, relation, label, and help text unchanged.
- Bumped the `am_master` manifest version.
- Files touched: `models/mail_message.py`, `models/__init__.py`, `__manifest__.py`.

Why:
- Some Amore features read chatter tracking values, and `base.group_system` was too restrictive for normal internal users.

## 2026-06-20 - Refine member and employee defaults

Datetime: 2026-06-20 16:03:14 +08

What changed:
- Set the default instructor base fee to `0.0`.
- Updated the member birthdate validation message to state the 12-year minimum.
- Bumped the `am_master` manifest version.
- Files touched: `models/employee.py`, `models/member.py`, `__manifest__.py`.

Why:
- Employee and member defaults need to match the latest operational validation wording and fee setup.

## 2026-06-14 - Enforce member age validation

Datetime: 2026-06-14 14:41:01 +08

What changed:
- Added member birthdate validation requiring members to be at least 11 years old.
- Cleaned a regular-expression warning in member helper logic.
- Files touched: `models/member.py`, `__manifest__.py`.

Why:
- Member records must reject dates of birth below the minimum allowed age.

## 2026-05-11 - Rewire member sales-order access

## What changed
- Added sales-user implied access to the role groups that need member-driven sales orders.
- Kept the member form button wiring intact while aligning the backend ACL path.

## Why
- The member form `New Order` action raised a `sale.order` access error during live permission testing.

## Files touched
- `security/amore_access.xml`
- `security/amore_roles.xml`
- `__manifest__.py`

## Remaining risks
- Future changes to sales ACLs or role-group wiring should be rechecked against the workbook matrix.
