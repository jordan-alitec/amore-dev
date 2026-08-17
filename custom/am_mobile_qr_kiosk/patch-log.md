# Patch Log

## Redis SSL setting persistence

Datetime: 2026-06-25 10:00:26 +08

- Explicitly save `am_kiosk_qr.redis_ssl` as `True` or `False` when Redis settings are saved.
- Explicitly read the stored Redis SSL parameter so the settings screen does not fall back to the default enabled state after SSL is disabled.
- Bumped module version for upgrade tracking.

Files touched:
- `__manifest__.py`
- `models/res_config_settings.py`
