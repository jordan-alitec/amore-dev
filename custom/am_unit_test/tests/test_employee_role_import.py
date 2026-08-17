# -*- coding: utf-8 -*-

import base64
import os
import tempfile
import zipfile
from xml.sax.saxutils import escape

from odoo import api
from odoo.exceptions import AccessError
from odoo.tests.common import tagged

from .common import AmUnitTestCase


def _write_minimal_xlsx(path, rows):
    shared = []
    shared_index = {}

    def shared_id(value):
        value = str(value)
        if value not in shared_index:
            shared_index[value] = len(shared)
            shared.append(value)
        return shared_index[value]

    row_xml = []
    for row_number, row in enumerate(rows, start=1):
        cells = []
        for col_number, value in enumerate(row):
            ref = "%s%s" % (chr(ord("A") + col_number), row_number)
            cells.append('<c r="%s" t="s"><v>%s</v></c>' % (ref, shared_id(value)))
        row_xml.append('<row r="%s">%s</row>' % (row_number, "".join(cells)))

    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
</Types>""",
        )
        archive.writestr(
            "xl/workbook.xml",
            """<?xml version="1.0" encoding="UTF-8"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<sheets><sheet name="Employee role" sheetId="1" r:id="rId1"/></sheets></workbook>""",
        )
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
</Relationships>""",
        )
        archive.writestr(
            "xl/sharedStrings.xml",
            """<?xml version="1.0" encoding="UTF-8"?>
<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">%s</sst>"""
            % "".join("<si><t>%s</t></si>" % escape(value) for value in shared),
        )
        archive.writestr(
            "xl/worksheets/sheet1.xml",
            """<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>%s</sheetData></worksheet>"""
            % "".join(row_xml),
        )


@tagged("post_install", "-at_install", "am_unit_test")
class TestEmployeeRoleImport(AmUnitTestCase):
    MODULE_VISIBILITY_GROUPS = [
        "am_view_access.group_module_fitness",
        "am_view_access.group_module_trainer",
        "am_view_access.group_module_wellness",
        "am_view_access.group_module_crm",
        "am_view_access.group_module_performance",
        "am_view_access.group_module_purchase",
    ]

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.company_registry = "HQ"
        cls.employee = cls.env["hr.employee"].create(
            {
                "name": "Jane Staff",
                "barcode": "1234",
                "company_id": cls.company.id,
            }
        )

    def _xlsx_path(self, rows):
        handle, path = tempfile.mkstemp(suffix=".xlsx")
        os.close(handle)
        _write_minimal_xlsx(path, rows)
        self.addCleanup(lambda: os.path.exists(path) and os.unlink(path))
        return path

    def test_import_creates_user_and_links_employee(self):
        path = self._xlsx_path(
            [
                ["nEmployeeID", "strEmployeeName", "strBranchCode", "Role"],
                ["1234", "Jane Staff", "HQ", "Member"],
            ]
        )

        result = self.env["am.employee.role.importer"].import_employee_roles(path)
        user = self.env["res.users"].search([("login", "=", "Jane Staff")], limit=1)

        self.assertEqual(result["created"], 1)
        self.assertEqual(result["skipped"], 0)
        self.assertEqual(self.employee.user_id, user)
        self.assertTrue(user.has_group("am_employee_role_import.group_member_viewer"))
        self.assertTrue(user.has_group("am_operation.group_sales"))
        self.assertTrue(user.has_group("am_employee_role_import.group_invoice_creator"))
        self.assertEqual(user.company_id, self.company)
        self.assertEqual(user.employee_role_import_role, "Member")

    def test_import_file_base64_uses_existing_role_matching(self):
        rpc_employee = self.env["hr.employee"].create(
            {"name": "RPC Staff", "barcode": "4321", "company_id": self.company.id}
        )
        path = self._xlsx_path(
            [
                ["nEmployeeID", "strEmployeeName", "strBranchCode", "Role"],
                ["4321", "RPC Staff", "HQ", "Member/ Customer Voice"],
            ]
        )
        with open(path, "rb") as handle:
            file_base64 = base64.b64encode(handle.read()).decode("ascii")

        result = api.call_kw(
            self.env["am.employee.role.importer"],
            "import_employee_roles_file",
            [
                "Employee role (1).xlsx",
                file_base64,
            ],
            {},
        )

        self.assertEqual(result["created"], 1)
        self.assertEqual(result["skipped"], 0)
        self.assertEqual(rpc_employee.user_id.employee_role_import_role, "Member/ Customer Voice")
        self.assertTrue(rpc_employee.user_id.has_group("am_employee_role_import.group_member_viewer"))
        self.assertTrue(rpc_employee.user_id.has_group("am_employee_role_import.group_customer_voice_user"))

    def test_ensure_imported_role_permissions_adds_missing_json_groups(self):
        path = self._xlsx_path(
            [
                ["nEmployeeID", "strEmployeeName", "strBranchCode", "Role"],
                ["1234", "Jane Staff", "HQ", "Member"],
            ]
        )
        self.env["am.employee.role.importer"].import_employee_roles(path)
        invoice_group = self.env.ref("am_employee_role_import.group_invoice_creator")
        self.employee.user_id.write({"groups_id": [(3, invoice_group.id)]})

        result = self.env["am.employee.role.importer"].ensure_imported_role_permissions()

        self.assertGreaterEqual(result["updated"], 1)
        self.assertTrue(self.employee.user_id.has_group("am_employee_role_import.group_invoice_creator"))

    def test_employee_viewer_has_direct_employee_menu_outside_master_config(self):
        group = self.env.ref("am_employee_role_import.group_employee_viewer")
        user = self.env["res.users"].with_context(no_reset_password=True).create(
            {
                "name": "Employee Viewer Menu User",
                "login": "employee.viewer.menu",
                "email": "employee.viewer.menu@example.com",
                "company_id": self.company.id,
                "company_ids": [(6, 0, [self.company.id])],
                "groups_id": [(6, 0, [group.id])],
            }
        )

        visible_menu_ids = self.env["ir.ui.menu"].with_user(user)._visible_menu_ids()

        self.assertIn(self.env.ref("am_employee_role_import.menu_employee_viewer_root").id, visible_menu_ids)
        self.assertIn(self.env.ref("am_employee_role_import.menu_employee_viewer_list").id, visible_menu_ids)
        self.assertNotIn(self.env.ref("am_master.menu_master_config").id, visible_menu_ids)

    def test_module_visibility_groups_are_wired_to_home_menus(self):
        expected_menu_groups = {
            "am_fitness.menu_fitness_root": "am_view_access.group_module_fitness",
            "am_personal_trainer.menu_trainer_root": "am_view_access.group_module_trainer",
            "am_wellness.menu_wellness_root": "am_view_access.group_module_wellness",
            "am_fitness_kiosk.menu_fitness_kiosk_root": "am_view_access.group_module_checkin",
            "am_fitness_monitor.menu_fitness_monitor": "am_view_access.group_module_checkin_monitor",
            "crm.crm_menu_root": "am_view_access.group_module_crm",
            "am_sale_commission.menu_commission_master": "am_view_access.group_module_performance",
            "purchase.menu_purchase_root": "am_view_access.group_module_purchase",
        }

        for menu_xmlid, group_xmlid in expected_menu_groups.items():
            menu = self.env.ref(menu_xmlid)
            group = self.env.ref(group_xmlid)
            self.assertIn(group, menu.groups_id, "%s should be gated by %s" % (menu_xmlid, group_xmlid))

    def test_import_assigns_module_visibility_groups_by_role(self):
        therapist = self.env["hr.employee"].create(
            {"name": "Therapist Visibility", "barcode": "7001", "company_id": self.company.id}
        )
        manager = self.env["hr.employee"].create(
            {"name": "Spa Manager Visibility", "barcode": "7002", "company_id": self.company.id}
        )
        branch = self.env["hr.employee"].create(
            {"name": "Branch Manager Visibility", "barcode": "7003", "company_id": self.company.id}
        )
        path = self._xlsx_path(
            [
                ["nEmployeeID", "strEmployeeName", "strBranchCode", "Role"],
                ["7001", "Therapist Visibility", "HQ", "Therapist"],
                ["7002", "Spa Manager Visibility", "HQ", "Spa Service Manager"],
                ["7003", "Branch Manager Visibility", "HQ", "Branch Manager"],
            ]
        )

        self.env["am.employee.role.importer"].import_employee_roles(path)

        self.assertTrue(therapist.user_id.has_group("am_view_access.group_module_wellness"))
        for group_xmlid in set(self.MODULE_VISIBILITY_GROUPS) - {"am_view_access.group_module_wellness"}:
            self.assertFalse(therapist.user_id.has_group(group_xmlid))
        therapist_visible_menu_ids = self.env["ir.ui.menu"].with_user(therapist.user_id)._visible_menu_ids()
        self.assertIn(self.env.ref("am_wellness.menu_wellness_root").id, therapist_visible_menu_ids)
        self.assertNotIn(self.env.ref("am_fitness.menu_fitness_root").id, therapist_visible_menu_ids)
        self.assertNotIn(self.env.ref("am_sale_commission.menu_commission_master").id, therapist_visible_menu_ids)

        self.assertTrue(manager.user_id.has_group("am_view_access.group_module_wellness"))
        self.assertTrue(manager.user_id.has_group("am_view_access.group_module_performance"))
        for group_xmlid in set(self.MODULE_VISIBILITY_GROUPS) - {
            "am_view_access.group_module_wellness",
            "am_view_access.group_module_performance",
        }:
            self.assertFalse(manager.user_id.has_group(group_xmlid))
        manager_visible_menu_ids = self.env["ir.ui.menu"].with_user(manager.user_id)._visible_menu_ids()
        self.assertIn(self.env.ref("am_wellness.menu_wellness_root").id, manager_visible_menu_ids)
        self.assertIn(self.env.ref("am_sale_commission.menu_commission_master").id, manager_visible_menu_ids)
        self.assertNotIn(self.env.ref("am_fitness.menu_fitness_root").id, manager_visible_menu_ids)

        for group_xmlid in self.MODULE_VISIBILITY_GROUPS:
            self.assertTrue(branch.user_id.has_group(group_xmlid))
        self.assertFalse(branch.user_id.has_group("am_view_access.group_module_checkin"))
        self.assertFalse(branch.user_id.has_group("am_view_access.group_module_checkin_monitor"))
        branch_visible_menu_ids = self.env["ir.ui.menu"].with_user(branch.user_id)._visible_menu_ids()
        for menu_xmlid in [
            "am_fitness.menu_fitness_root",
            "am_personal_trainer.menu_trainer_root",
            "am_wellness.menu_wellness_root",
            "crm.crm_menu_root",
            "am_sale_commission.menu_commission_master",
            "purchase.menu_purchase_root",
        ]:
            self.assertIn(self.env.ref(menu_xmlid).id, branch_visible_menu_ids)
        self.assertNotIn(self.env.ref("am_fitness_kiosk.menu_fitness_kiosk_root").id, branch_visible_menu_ids)
        self.assertNotIn(self.env.ref("am_fitness_monitor.menu_fitness_monitor").id, branch_visible_menu_ids)

    def test_import_skips_missing_employee_with_report(self):
        path = self._xlsx_path(
            [
                ["nEmployeeID", "strEmployeeName", "strBranchCode", "Role"],
                ["9999", "Missing Staff", "HQ", "Member"],
            ]
        )

        result = self.env["am.employee.role.importer"].import_employee_roles(path)

        self.assertEqual(result["created"], 0)
        self.assertEqual(result["skipped"], 1)
        self.assertIn("Employee not found by Staff ID", result["errors_csv"])

    def test_import_assigns_admin_and_system_groups(self):
        admin_employee = self.env["hr.employee"].create(
            {"name": "Admin Staff", "barcode": "5678", "company_id": self.company.id}
        )
        path = self._xlsx_path(
            [
                ["nEmployeeID", "strEmployeeName", "strBranchCode", "Role"],
                ["5678", "Admin Staff", "HQ", "Admin"],
            ]
        )

        self.env["am.employee.role.importer"].import_employee_roles(path)
        user = admin_employee.user_id

        self.assertTrue(user.has_group("am_master.group_admin"))
        self.assertTrue(user.has_group("base.group_system"))

    def test_member_role_cannot_open_customer_voice_but_customer_voice_role_can(self):
        member_employee = self.env["hr.employee"].create(
            {"name": "Member Only Staff", "barcode": "2468", "company_id": self.company.id}
        )
        voice_employee = self.env["hr.employee"].create(
            {"name": "Voice Staff", "barcode": "1357", "company_id": self.company.id}
        )
        path = self._xlsx_path(
            [
                ["nEmployeeID", "strEmployeeName", "strBranchCode", "Role"],
                ["2468", "Member Only Staff", "HQ", "Member"],
                ["1357", "Voice Staff", "HQ", "Member/ Customer Voice"],
            ]
        )

        self.env["am.employee.role.importer"].import_employee_roles(path)

        voice = self.env["am.customer.voice"].create({"message": "Import access check"})
        with self.assertRaises(AccessError):
            voice.with_user(member_employee.user_id).check_access_rights("read")
        self.assertTrue(voice.with_user(voice_employee.user_id).check_access_rights("read"))
