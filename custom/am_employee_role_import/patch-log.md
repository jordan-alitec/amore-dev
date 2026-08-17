# Patch Log

## 2026-06-30 - Add Front Desk role import alias

Datetime: 2026-06-30 22:05:43 +08

What changed:
- Added `Front Desk` as a role alias matching the existing Customer Service group mapping.
- Bumped the `am_employee_role_import` manifest version.
- Files touched: `config/role_group_mapping.json`, `__manifest__.py`.

Why:
- Future employee role imports should accept the new Front Desk wording without breaking older Customer Service workbooks.

## 2026-05-19 - JSON-backed employee role import

## What changed
- Added XML-RPC scripts for importing employee role workbooks and reapplying
  role permissions from the module JSON mapping.
- Stored the imported employee role on `res.users` for later permission
  maintenance.
- Moved role-to-group assignments into `config/role_group_mapping.json`.
- Added essential sale and invoice permissions for imported roles.
- Added direct employee-viewer menu access outside the admin-only Master Config
  tree.
- Wired imported roles to the new `am_view_access` module visibility groups.

## Why
- Employee role imports need to be runnable externally, repeatable after JSON
  mapping changes, and auditable from the user record.
- Module home-page visibility needs to follow imported roles without granting
  unrelated admin configuration menus.

## Files touched
- `__manifest__.py`
- `config/role_group_mapping.json`
- `models/__init__.py`
- `models/employee_role_importer.py`
- `models/res_users.py`
- `scripts/rpc_ensure_employee_role_permissions.py`
- `scripts/rpc_import_employee_roles.py`
- `views/menu_access.xml`
- `views/res_users_views.xml`

## Remaining risks
- `--replace-groups` intentionally rewrites user groups and should only be used
  when manual group assignments are expected to be discarded.
- Existing imported users must run the ensure function after future JSON edits
  if they need newly added permissions.
