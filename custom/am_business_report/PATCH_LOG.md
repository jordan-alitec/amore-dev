# PATCH LOG

## 2026-05-19

- Added an explicit `All Branches` option to the Instructor Attendance Report branch filter so users can view instructor teaching across all accessible outlets.
- Reduced the Instructor Attendance Report header, legend, week grid, card, and badge sizing to show more sessions on screen.
- Kept the existing empty branch filter behavior, where no selected branch means no `company_id` domain is applied.

Files touched:
- `__manifest__.py`
- `static/src/js/instructor_attendance_board.js`
- `static/src/xml/instructor_attendance_board.xml`

Remaining risks:
- Browser rendering should be checked after asset cache refresh on any long-lived user session.

## 2026-05-11

- Added POS Terminal to Daily Closing raw data so closing data can be grouped by terminal where payment/move terminal context exists.
- Updated the Daily Closing detail view and CSV export to show POS Terminal per transaction while keeping the top Weekly Trend grouped by date and journal only.
- Added terminal-level aggregation data to the Daily Closing client action response without changing posted accounting amounts.
- Added `am_pos_terminal` as a dependency because the report now reads POS Terminal fields from accounting records.
- Preserved existing journal totals and branch/date filtering behavior.

## 2026-04-28

- Enhanced the Sales Ranking report with a new “Balance to Hit Sales Target” column in both the backend report/grid and the OWL leaderboard UI.
- Added a multi-select Product Category filter to the Sales Ranking leaderboard so the ranking can be narrowed by one or more product categories.
- Centralized leaderboard loading through a report helper so the frontend can request filtered ranking rows without changing the existing sales target logic.
- Refined the Product Category filter to behave more like Odoo `many2many_tags`, with inline chips, a cleaner underline-style entry area, and click-to-open tag entry for faster multi-selection.
