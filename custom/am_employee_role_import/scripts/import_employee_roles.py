# -*- coding: utf-8 -*-

import os


candidate_paths = [
    os.environ.get("EMPLOYEE_ROLE_XLSX_PATH"),
    "/Users/jordan/Downloads/Employee role (1).xlsx",
    "/mnt/client/Employee role (1).xlsx",
]
path = next((candidate for candidate in candidate_paths if candidate and os.path.exists(candidate)), False)
if not path:
    raise FileNotFoundError(
        "Employee role workbook not found in: %s"
        % ", ".join(candidate for candidate in candidate_paths if candidate)
    )

result = env["am.employee.role.importer"].sudo().import_employee_roles(path)
print("Created: %s" % result["created"])
print("Updated: %s" % result["updated"])
print("Skipped: %s" % result["skipped"])
print(result["errors_csv"])
