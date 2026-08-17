# Patch Log

## 2026-06-20 - Rename stock send menus to IBT

Datetime: 2026-06-20 00:00:00 +08

What changed:
- Renamed the Sends Issued action and menu to `IBT OUT`.
- Renamed the Sends Received action and menu to `IBT IN`.
- Bumped the `am_stock_request` manifest version.
- Files touched: `views/stock_send_views.xml`, `views/menu.xml`, `__manifest__.py`.

Why:
- Inter-branch transfer send menus should use the requested IBT naming.
