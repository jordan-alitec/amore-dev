# Patch Log

## 2026-06-15 - Restrict reporting access by Amore roles

Datetime: 2026-06-15 12:31:05 +08

What changed:
- Restricted revenue, attendance, daily closing, instructor fee, and sales ranking report menus/actions to mapped Amore role groups.
- Aligned report model read ACLs with the visible menu groups.
- Documented the report access mapping derived from the employee role spreadsheet.
- Files touched: `security/ir.model.access.csv`, `views/*.xml`, `wizard/daily_closing_report_wizard_view.xml`, `document/report_access_mapping.md`, `__manifest__.py`.

Why:
- Report menus should not be visible to users who later fail with report model access errors.
- The available role spreadsheet did not provide a full per-report matrix, so the mapping is intentionally conservative.

## 2026-06-14 - Restrict branch fitness attendance access

Datetime: 2026-06-14 14:41:01 +08

What changed:
- Added a model helper for class attendance report settings so Branch Manager users do not read `ir.config_parameter` directly.
- Restricted the Branch Fitness Attendance menu to Branch Manager users.
- Files touched: `models/business_report_class_attendance.py`, `static/src/js/class_attendance_board.js`, `views/business_report_class_attendance_views.xml`, `__manifest__.py`.

Why:
- Branch users need report access without broad Administration/Settings permission.

## 2026-05-25 - Count class show-ups in instructor attendance

Datetime: 2026-05-25 12:54:56 +08

### What changed
- Counted both `attended` and `show_up` class bookings in instructor attendance reports.
- Kept existing report models and SQL view structure unchanged.

### Why
- Instructor attendance counts should reflect members who attended or showed up.

### Files touched
- `models/business_report_class_attendance.py`
- `models/business_report_instructor_attendance.py`
- `models/business_report_instructor_attendance_detail.py`
- `models/instructor_fee_report.py`
- `__manifest__.py`
