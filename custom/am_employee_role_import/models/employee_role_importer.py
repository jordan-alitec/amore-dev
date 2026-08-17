# -*- coding: utf-8 -*-

import base64
import binascii
import csv
import io
import json
import os
import re
import tempfile
import zipfile
from xml.etree import ElementTree

from odoo import api, models
from odoo.modules.module import get_module_resource


XML_NS = {
    "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
}
OFFICE_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


class EmployeeRoleImporter(models.AbstractModel):
    _name = "am.employee.role.importer"
    _description = "Amore Employee Role Importer"

    REQUIRED_COLUMNS = ["nEmployeeID", "strEmployeeName", "strBranchCode", "Role"]

    def _normalize_text(self, value):
        return re.sub(r"\s+", " ", str(value or "").strip())

    def _role_mapping_path(self):
        return get_module_resource("am_employee_role_import", "config", "role_group_mapping.json")

    def _role_group_mapping(self):
        path = self._role_mapping_path()
        if not path:
            raise ValueError("Role group mapping JSON was not found.")
        with open(path, "r", encoding="utf-8") as mapping_file:
            mapping = json.load(mapping_file)
        return mapping

    def _role_group_xmlids(self, role):
        normalized_role = self._normalize_text(role)
        mapping = self._role_group_mapping()
        role_xmlids = mapping.get("roles", {}).get(normalized_role)
        if role_xmlids is None:
            return False, ["Unknown role: %s" % normalized_role]

        xmlids = []
        for xmlid in mapping.get("essential_group_xmlids", []) + role_xmlids:
            if xmlid not in xmlids:
                xmlids.append(xmlid)
        return xmlids, []

    def _read_shared_strings(self, archive):
        if "xl/sharedStrings.xml" not in archive.namelist():
            return []
        root = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
        values = []
        for item in root.findall("main:si", XML_NS):
            parts = [node.text or "" for node in item.findall(".//main:t", XML_NS)]
            values.append("".join(parts))
        return values

    def _cell_value(self, cell, shared_strings):
        cell_type = cell.attrib.get("t")
        value_node = cell.find("main:v", XML_NS)
        if value_node is None:
            inline = cell.find("main:is/main:t", XML_NS)
            return inline.text if inline is not None else ""
        raw = value_node.text or ""
        if cell_type == "s":
            return shared_strings[int(raw)]
        return raw

    def _column_index(self, cell_ref):
        letters = re.sub(r"[^A-Z]", "", cell_ref.upper())
        index = 0
        for char in letters:
            index = index * 26 + ord(char) - ord("A") + 1
        return index - 1

    def _sheet_path(self, archive, workbook, sheet_name):
        rels = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        rel_targets = {
            rel.attrib["Id"]: rel.attrib["Target"]
            for rel in rels.findall("rel:Relationship", XML_NS)
        }
        for sheet in workbook.findall("main:sheets/main:sheet", XML_NS):
            if sheet.attrib.get("name") == sheet_name:
                rel_id = sheet.attrib["{%s}id" % OFFICE_REL_NS]
                target = rel_targets[rel_id].lstrip("/")
                return target if target.startswith("xl/") else "xl/%s" % target
        return False

    def _employee_role_rows_from_xlsx(self, path):
        with zipfile.ZipFile(path) as archive:
            shared_strings = self._read_shared_strings(archive)
            workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
            sheet_path = self._sheet_path(archive, workbook, "Employee role")
            if not sheet_path:
                raise ValueError("Sheet 'Employee role' was not found.")

            sheet_root = ElementTree.fromstring(archive.read(sheet_path))
            rows = []
            for row in sheet_root.findall(".//main:sheetData/main:row", XML_NS):
                values = {}
                for cell in row.findall("main:c", XML_NS):
                    values[self._column_index(cell.attrib["r"])] = self._cell_value(cell, shared_strings)
                if values:
                    rows.append([values.get(idx, "") for idx in range(max(values) + 1)])

        if not rows:
            return []
        headers = [self._normalize_text(value) for value in rows[0]]
        missing = [column for column in self.REQUIRED_COLUMNS if column not in headers]
        if missing:
            raise ValueError("Missing required columns: %s" % ", ".join(missing))

        result = []
        for number, raw_row in enumerate(rows[1:], start=2):
            values = dict(zip(headers, raw_row))
            result.append(
                {
                    "row": number,
                    "staff_id": self._normalize_text(values.get("nEmployeeID")),
                    "name": self._normalize_text(values.get("strEmployeeName")),
                    "branch_code": self._normalize_text(values.get("strBranchCode")),
                    "role": self._normalize_text(values.get("Role")),
                }
            )
        return result

    def _groups_for_role(self, role):
        xmlids, errors = self._role_group_xmlids(role)
        if errors:
            return False, errors

        groups = self.env["res.groups"]
        for xmlid in xmlids:
            group = self.env.ref(xmlid, raise_if_not_found=False)
            if group:
                groups |= group
            else:
                errors.append("Missing group XML ID: %s" % xmlid)
        return groups, errors

    def _csv_report(self, errors):
        output = io.StringIO()
        writer = csv.DictWriter(
            output,
            fieldnames=["row", "staff_id", "name", "branch_code", "role", "reason"],
        )
        writer.writeheader()
        writer.writerows(errors)
        return output.getvalue()

    def import_employee_roles(self, xlsx_path, update_existing=True):
        created = self.env["res.users"]
        updated = self.env["res.users"]
        skipped = []

        for row in self._employee_role_rows_from_xlsx(xlsx_path):
            if not row["staff_id"] or not row["name"] or not row["branch_code"] or not row["role"]:
                skipped.append(dict(row, reason="Missing required row value"))
                continue

            employee = self.env["hr.employee"].sudo().search([("barcode", "=", row["staff_id"])], limit=2)
            if not employee:
                skipped.append(dict(row, reason="Employee not found by Staff ID"))
                continue
            if len(employee) > 1:
                skipped.append(dict(row, reason="Multiple employees found by Staff ID"))
                continue

            company = self.env["res.company"].sudo().search(
                [("company_registry", "=", row["branch_code"])],
                limit=1,
            )
            if not company:
                skipped.append(dict(row, reason="Branch company not found"))
                continue

            groups, group_errors = self._groups_for_role(row["role"])
            if group_errors:
                skipped.append(dict(row, reason="; ".join(group_errors)))
                continue

            values = {
                "name": row["name"],
                "login": row["name"],
                "password": row["staff_id"],
                "company_id": company.id,
                "company_ids": [(6, 0, [company.id])],
                "groups_id": [(6, 0, groups.ids)],
                "employee_role_import_role": row["role"],
            }
            user = self.env["res.users"].sudo().search([("login", "=", row["name"])], limit=1)
            if user:
                if not update_existing:
                    skipped.append(dict(row, reason="User login already exists"))
                    continue
                user.write(values)
                updated |= user
            else:
                user = self.env["res.users"].sudo().create(values)
                created |= user

            employee.sudo().write({"user_id": user.id, "company_id": company.id})

        return {
            "created": len(created),
            "updated": len(updated),
            "skipped": len(skipped),
            "errors_csv": self._csv_report(skipped),
        }

    @api.model
    def ensure_imported_role_permissions(self, replace_groups=False):
        updated = self.env["res.users"]
        skipped = []
        users = self.env["res.users"].sudo().search([("employee_role_import_role", "!=", False)])

        for user in users:
            groups, group_errors = self._groups_for_role(user.employee_role_import_role)
            if group_errors:
                skipped.append(
                    {
                        "row": "",
                        "staff_id": "",
                        "name": user.name,
                        "branch_code": user.company_id.company_registry or "",
                        "role": user.employee_role_import_role,
                        "reason": "; ".join(group_errors),
                    }
                )
                continue

            if replace_groups:
                user.write({"groups_id": [(6, 0, groups.ids)]})
                updated |= user
                continue

            missing_groups = groups - user.groups_id
            if missing_groups:
                user.write({"groups_id": [(4, group_id) for group_id in missing_groups.ids]})
                updated |= user

        return {
            "checked": len(users),
            "updated": len(updated),
            "skipped": len(skipped),
            "errors_csv": self._csv_report(skipped),
        }

    @api.model
    def import_employee_roles_file(self, filename, file_base64, update_existing=True):
        if not file_base64:
            raise ValueError("Employee role workbook payload is required.")

        safe_filename = os.path.basename(filename or "")
        if safe_filename and not safe_filename.lower().endswith(".xlsx"):
            raise ValueError("Only .xlsx employee role workbooks are supported.")

        try:
            content = base64.b64decode(file_base64, validate=True)
        except (binascii.Error, TypeError):
            raise ValueError("Invalid base64 workbook payload.")

        fd, path = tempfile.mkstemp(prefix="am_employee_role_import_", suffix=".xlsx")
        try:
            with os.fdopen(fd, "wb") as output:
                output.write(content)
            return self.import_employee_roles(path, update_existing=update_existing)
        finally:
            if os.path.exists(path):
                os.unlink(path)
