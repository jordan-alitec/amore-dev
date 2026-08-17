# PATCH LOG

## 2026-04-27

- Added a centralized "Mobile Apps Base URL" setting (`ir.config_parameter` `amore.mobile_apps_base_url`) and refactored outbound calls (waitlist update, mobile notification delivery, and member declaration API) to accept relative paths and build full URLs via the base URL, avoiding hardcoded full endpoints.

## 2026-04-28

- Implemented outbound catalog sync from Odoo to the external mobile API using `mobile_apps_base_url` and `POST /api/odoo/catalog-update`.
- Added non-blocking `create()`, `write()`, and `unlink()` hooks on `product.template` and `product.product` to publish catalog changes after record changes.
- Standardized catalog routing so products and package-type products share the same Odoo product model and are separated only by catalog fields such as `detailed_type` and package-related flags; event products remain routed separately only when `is_event` is set.
