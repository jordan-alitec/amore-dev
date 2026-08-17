# Patch Log

## 2026-05-25 - Sort sale sessions by earliest date

Datetime: 2026-05-25 12:54:56 +08

### What changed
- Set `amore.sale.session` default ordering to `session_date asc, id asc`.
- Applied the same ordering to the sale session tree view.

### Why
- Sale sessions should list from the earliest date first by default.

### Files touched
- `models/sale_session.py`
- `views/sale_session_views.xml`
- `__manifest__.py`

## 2026-05-11 - Sale session journal terminal breakdown

- Added `amore.sale.session.journal_terminal_summary` to store session payment totals by journal and POS terminal label.
- Added `journal_terminal_summary_ids` to sale sessions and compute it together with the existing journal summary.
- Added a new `Journal Breakdown` page to `am_operation_session.view_amore_sale_session_form`.
- Added access rules for the new breakdown model.
- Kept `am_operation_session` independent from `am_pos_terminal` to avoid the existing dependency cycle through `am_sale_ui`.

Files touched:
- `__manifest__.py`
- `models/sale_session.py`
- `security/ir.model.access.csv`
- `views/sale_session_views.xml`

Remaining risks:
- Existing sessions need `Compute Payment Summary` or session closing to populate the new breakdown rows.
- POS terminal is stored as a snapshot label/id so the module does not introduce a hard dependency cycle.
