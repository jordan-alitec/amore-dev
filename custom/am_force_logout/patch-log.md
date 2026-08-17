# Patch Log

## 2026-05-25 - Add end-of-day force logout

Datetime: 2026-05-25 12:54:56 +08

### What changed
- Added a new `am_force_logout` module.
- Added a daily midnight SG/MY cron to invalidate active user sessions.
- Added a technical timestamp to `res.users` session token fields.

### Why
- At day close, all active browser sessions should be forced to log in again.

### Files touched
- `__init__.py`
- `__manifest__.py`
- `data/ir_cron.xml`
- `models/__init__.py`
- `models/res_users.py`
