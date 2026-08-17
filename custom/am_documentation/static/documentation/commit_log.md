# Commit Log

## 2026-04-27

### feat: move declaration signing flow into standalone module

- Added the `am_mobile_member_declaration` module to own the Admin Member API integration.
- Kept `am_operation` and `am_partner_ui` back to their original responsibility boundaries.
- The module adds API settings, a member form action, and the declaration signing button.

## 2026-04-27

### feat: add admin declaration signing flow for member UI

- Added Odoo settings for the Admin Member API URL, authorization header, and timeout.
- Added a member form action that calls the external admin-members API and opens the returned declaration signing URL.
- Added declaration status visibility and a `Declaration Form` button to the member UI.
- Verified the module upgrade on database `230426-amore-test3`.
- Operational note: refreshed stale test-database view records for old `filtered_product_ids` sale-order customizations so the upgrade could complete. This database cleanup is not part of the git diff.
