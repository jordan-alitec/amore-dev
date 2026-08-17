# Patch Log

## Declaration API Base URL Reuse

Datetime: 2026-05-25 17:29:09 +08

What changed:
- Removed the editable declaration API path setting.
- Reused the shared mobile apps base URL with a fixed declaration API path.
- Bumped the `am_mobile_member_declaration` manifest version.

Why it changed:
- Declaration signing links should use the same mobile apps base URL setting
  instead of maintaining a separate configurable API prefix.

Files touched:
- `models/res_config_settings.py`
- `models/res_partner.py`
- `views/res_config_settings_views.xml`
- `__manifest__.py`
