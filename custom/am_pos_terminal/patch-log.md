# Patch Log

## 2026-06-30 - Decouple POS terminal user fields

Datetime: 2026-06-30 22:05:43 +08

What changed:
- Removed the hard dependency on `am_sale_ui` from `am_pos_terminal`.
- Removed the optional POS-panel sale-order view from the module data list.
- Added cleanup XML for the obsolete optional inherited sale-order view.
- Bumped the `am_pos_terminal` manifest version.
- Files touched: `__manifest__.py`, `data/remove_obsolete_am_sale_ui_view.xml`.

Why:
- POS terminal user fields must load even when optional sale UI modules are inconsistent, otherwise the Users form can crash on missing field metadata.
