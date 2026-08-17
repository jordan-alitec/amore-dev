# Reporting Access Mapping

## Source

The reference file `/Users/jordan/Downloads/Employee role.xlsx` lists employee roles and several report-related role notes. It does not define a complete report-by-report permission matrix.

## Applied Mapping

- Revenue reports and sales data: `am_master.group_spa_mship_manager`, `am_master.group_branch_manager` and groups implied by Branch Manager, such as Area Manager and Administrator.
- Attendance reports, instructor attendance, instructor fee, sales ranking, and daily closing: `am_master.group_branch_manager` and groups implied by Branch Manager.
- Lower roles such as Therapist, Member, Customer Service, Sales Consultant, and Supervisor are not granted reporting menu access by this mapping.

## Notes

The mapping keeps model read access aligned with menu access so users do not see a report menu and then fail on model access.
If Amore provides a detailed per-report matrix later, this file and the XML/ACL groups should be updated together.
