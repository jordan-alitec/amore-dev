# Patch Log

## 2026-05-05 - Restrict Sale Cancellation Review

- Restricted custom sale order cancellation to `Amore Spa / Membership Manager`.
- Added server-side guards on sale order cancellation and the cancellation confirmation wizard.
- Limited the sale order Cancel button, wizard confirmation button, and wizard model access to `am_master.group_spa_mship_manager`.
- Preserved existing package usage checks and normal cancellation behavior once the role check passes.

Files touched:

- `models/sale.py`
- `security/ir.model.access.csv`
- `views/sale.xml`
- `wizard/wiz_cancel_confirm.py`
- `wizard/wiz_cancel_confirm.xml`

Remaining risks:

- Manual browser verification with users from each role group is still recommended.
- The module depends on `am_master.group_spa_mship_manager` remaining the canonical Spa / Membership Manager group.

## 2026-06-29 - Move sale cancellation to capability group

Datetime: 2026-06-29 12:47:11 +08

- Replaced direct Spa/Membership Manager group checks with `am_view_access.cap_sale_order_cancel`.
- Updated the cancel wizard ACL and button visibility to use the same capability group.
- Added the `am_view_access` dependency and bumped the module version from `16.0.0.0.0.1` to `16.0.0.0.0.2`.

Files touched:
- `__manifest__.py`
- `models/sale.py`
- `security/ir.model.access.csv`
- `views/sale.xml`
- `wizard/wiz_cancel_confirm.py`
- `wizard/wiz_cancel_confirm.xml`

## 2026-07-01 - Break sale cancel access dependency cycle

Datetime: 2026-07-01 07:12:36 +08

- Removed the `am_view_access` dependency from `am_sale_cancel`.
- Restored sale cancellation checks, wizard access, and button visibility to `am_master.group_spa_mship_manager`.
- Bumped the module version from `16.0.0.0.0.2` to `16.0.0.0.0.3`.

Files touched:
- `__manifest__.py`
- `models/sale.py`
- `security/ir.model.access.csv`
- `views/sale.xml`
- `wizard/wiz_cancel_confirm.py`
- `wizard/wiz_cancel_confirm.xml`
