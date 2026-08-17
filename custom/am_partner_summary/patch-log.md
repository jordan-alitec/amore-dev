# Patch Log

## 2026-06-20 - Show division in sale summary

Datetime: 2026-06-20 00:00:00 +08

What changed:
- Added a readonly `division` field to the sale summary wizard.
- Copied `sale.order.division` into each generated sale summary line.
- Displayed Division before Amount in the sale summary tree.
- Bumped the `am_partner_summary` manifest version.

Why:
- Staff need to see the sale division alongside receipt amounts in member sale summaries.

## 2026-04-29 - Open sale preview in backend form

## What changed
- Updated the sale summary preview action to open the backend `sale.order` form directly instead of generating a public portal URL.

## Why
- The preview should take users to the internal sale order record tied to the member, not into the portal access flow.

## Files touched
- `wizards/wiz_sale_summary.py`

## Remaining risks
- The action assumes the referenced sale order still exists; if the record was deleted, the preview button will simply do nothing.
