# Employee Role Import Strict Access Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a strict-access Odoo import path that reads `/Users/jordan/Downloads/Employee role (1).xlsx`, creates users, assigns role-specific permissions, links them to employees by Staff ID, and emits an error report for skipped rows.

**Architecture:** Add a focused addon, `am_employee_role_import`, that owns the new strict role groups, access rewiring, and import logic. Keep the importer callable from Odoo shell so it can run once without adding UI complexity. Use a dependency-free `.xlsx` reader based on Python standard library ZIP/XML parsing to avoid new packages.

**Tech Stack:** Odoo 16, Python 3, XML security records, CSV ACL files, `odoo.tests.common.TransactionCase`, standard library `zipfile` and `xml.etree.ElementTree`.

---

## Current Decisions

- Use only the `Employee role` sheet.
- Ignore `Sheet1`.
- Link staff by `hr.employee.barcode == nEmployeeID`.
- Skip rows with no matching employee and include them in an error report.
- Create users with `login = strEmployeeName`.
- Set initial password to `nEmployeeID`.
- Set branch company from `res.company.company_registry == strBranchCode`.
- For `Admin`, assign both `am_master.group_admin` and `base.group_system`.
- Implement strict role security, not menu-only access.

## Role Matrix

| Excel Role | Groups to assign |
| --- | --- |
| Therapist | `base.group_user`, `am_master.group_wellness_therapist` |
| Sale Consultant | `base.group_user`, `am_operation.group_sales`, `am_view_access.cap_member_create` |
| Customer Service | `base.group_user`, `am_master.group_customer_service`, `am_view_access.cap_member_create` |
| Supervisor | `base.group_user`, `am_master.group_supervisor`, `am_view_access.cap_member_create`, `am_view_access.cap_pos_commission_lock_month` |
| Spa Service Manager | `base.group_user`, `am_master.group_spa_mship_manager`, `am_view_access.cap_member_create`, `am_view_access.cap_member_update_sensitive`, `am_view_access.cap_nric_update`, `am_view_access.cap_pos_commission_lock_month` |
| Membership  Manager | same as Spa Service Manager |
| Branch Manager | existing branch manager template group set |
| Area Manager | existing area manager template group set |
| Admin | existing admin group set plus `base.group_system` |
| Member | `am_employee_role_import.group_member_viewer` |
| Sales reporting/ Member/ View Stock Balance | `group_member_viewer`, `group_sales_reporting_viewer`, `group_stock_balance_viewer` |
| Employee/Performance | `group_employee_viewer`, `group_staff_performance_viewer` |
| Inventory | `stock.group_stock_user`, `am_stock_request.group_stock_request_user` |
| Member/ Customer Voice | `group_member_viewer`, `group_customer_voice_user`, `group_invoice_creator` |
| View stock Balance, class attendance report / Master Class Schedule Set up | `group_stock_balance_viewer`, `group_class_attendance_viewer`, `group_master_schedule_manager` |
| View Class attendance report, Staff performance | `group_class_attendance_viewer`, `group_staff_performance_viewer` |

## File Structure

- Create: `custom/am_employee_role_import/__init__.py`
  - Loads model package.
- Create: `custom/am_employee_role_import/__manifest__.py`
  - Defines dependencies and data file order.
- Create: `custom/am_employee_role_import/security/role_groups.xml`
  - Defines new role/capability groups.
- Create: `custom/am_employee_role_import/security/strict_acl_overrides.xml`
  - Reassigns broad ACL records away from `base.group_user` or empty group when strict control is needed.
- Create: `custom/am_employee_role_import/security/ir.model.access.csv`
  - Adds new read-only ACLs for the new strict groups.
- Create: `custom/am_employee_role_import/views/menu_access.xml`
  - Assigns menu visibility to strict groups.
- Create: `custom/am_employee_role_import/models/__init__.py`
  - Loads importer models.
- Create: `custom/am_employee_role_import/models/employee_role_importer.py`
  - Implements workbook parsing, role mapping, user creation/update, employee linking, and error report generation.
- Create: `custom/am_employee_role_import/scripts/import_employee_roles.py`
  - Odoo shell entrypoint for the real Excel file.
- Modify: `custom/am_unit_test/__manifest__.py`
  - Add `am_employee_role_import` dependency.
- Create: `custom/am_unit_test/tests/test_employee_role_import.py`
  - Covers strict role mapping, skipped employee errors, branch company assignment, duplicate user handling, and employee-user linking.

---

### Task 1: Add the Import Addon Skeleton

**Files:**
- Create: `custom/am_employee_role_import/__init__.py`
- Create: `custom/am_employee_role_import/__manifest__.py`
- Create: `custom/am_employee_role_import/models/__init__.py`

- [ ] **Step 1: Create the module package files**

```python
# custom/am_employee_role_import/__init__.py
from . import models
```

```python
# custom/am_employee_role_import/models/__init__.py
from . import employee_role_importer
```

```python
# custom/am_employee_role_import/__manifest__.py
# -*- coding: utf-8 -*-

{
    "name": "Amore Employee Role Import",
    "version": "16.0.1.0.0",
    "category": "Alitec",
    "summary": "Strict access roles and Excel user import for Amore employees",
    "author": "ALITEC PTE. LTD.",
    "website": "www.alitec.sg",
    "depends": [
        "base",
        "hr",
        "account",
        "stock",
        "am_master",
        "am_operation",
        "am_partner_ui",
        "am_customer_voice",
        "am_sale_ui",
        "am_sale_commission",
        "am_business_report",
        "am_stock_request",
        "am_view_access",
    ],
    "data": [
        "security/role_groups.xml",
        "security/ir.model.access.csv",
        "security/strict_acl_overrides.xml",
        "views/menu_access.xml",
    ],
    "installable": True,
    "application": False,
    "license": "LGPL-3",
}
```

- [ ] **Step 2: Run module syntax validation**

Run:

```bash
python3 -m py_compile custom/am_employee_role_import/__manifest__.py custom/am_employee_role_import/__init__.py custom/am_employee_role_import/models/__init__.py
```

Expected: command exits `0`.

- [ ] **Step 3: Commit**

```bash
git add custom/am_employee_role_import
git commit -m "Introduce employee role import addon scaffold"
```

---

### Task 2: Define Strict Role Groups

**Files:**
- Create: `custom/am_employee_role_import/security/role_groups.xml`

- [ ] **Step 1: Add role/capability groups**

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <record model="ir.module.category" id="module_category_employee_role_import">
        <field name="name">Amore Imported Roles</field>
        <field name="description">Strict access groups used by Employee role Excel import</field>
        <field name="sequence">8</field>
    </record>

    <record id="group_member_viewer" model="res.groups">
        <field name="name">Amore: Member Viewer</field>
        <field name="category_id" ref="module_category_employee_role_import"/>
        <field name="implied_ids" eval="[(4, ref('base.group_user'))]"/>
    </record>

    <record id="group_sales_reporting_viewer" model="res.groups">
        <field name="name">Amore: Sales Reporting Viewer</field>
        <field name="category_id" ref="module_category_employee_role_import"/>
        <field name="implied_ids" eval="[(4, ref('base.group_user'))]"/>
    </record>

    <record id="group_stock_balance_viewer" model="res.groups">
        <field name="name">Amore: Stock Balance Viewer</field>
        <field name="category_id" ref="module_category_employee_role_import"/>
        <field name="implied_ids" eval="[(4, ref('base.group_user'))]"/>
    </record>

    <record id="group_employee_viewer" model="res.groups">
        <field name="name">Amore: Employee Viewer</field>
        <field name="category_id" ref="module_category_employee_role_import"/>
        <field name="implied_ids" eval="[(4, ref('base.group_user')), (4, ref('hr.group_hr_user'))]"/>
    </record>

    <record id="group_staff_performance_viewer" model="res.groups">
        <field name="name">Amore: Staff Performance Viewer</field>
        <field name="category_id" ref="module_category_employee_role_import"/>
        <field name="implied_ids" eval="[(4, ref('base.group_user'))]"/>
    </record>

    <record id="group_customer_voice_user" model="res.groups">
        <field name="name">Amore: Customer Voice User</field>
        <field name="category_id" ref="module_category_employee_role_import"/>
        <field name="implied_ids" eval="[(4, ref('base.group_user'))]"/>
    </record>

    <record id="group_invoice_creator" model="res.groups">
        <field name="name">Amore: Invoice Creator</field>
        <field name="category_id" ref="module_category_employee_role_import"/>
        <field name="implied_ids" eval="[(4, ref('base.group_user')), (4, ref('account.group_account_invoice'))]"/>
    </record>

    <record id="group_class_attendance_viewer" model="res.groups">
        <field name="name">Amore: Class Attendance Viewer</field>
        <field name="category_id" ref="module_category_employee_role_import"/>
        <field name="implied_ids" eval="[(4, ref('base.group_user'))]"/>
    </record>

    <record id="group_master_schedule_manager" model="res.groups">
        <field name="name">Amore: Master Class Schedule Manager</field>
        <field name="category_id" ref="module_category_employee_role_import"/>
        <field name="implied_ids" eval="[(4, ref('base.group_user'))]"/>
    </record>
</odoo>
```

- [ ] **Step 2: Upgrade only this module**

Run:

```bash
docker compose -f docker/amore/docker-compose.yml run --rm web odoo -c /etc/odoo/odoo.conf -d 140526-amore-live -u am_employee_role_import --stop-after-init
```

Expected: module installs or upgrades without XML errors.

- [ ] **Step 3: Commit**

```bash
git add custom/am_employee_role_import/security/role_groups.xml custom/am_employee_role_import/__manifest__.py
git commit -m "Define strict imported employee role groups"
```

---

### Task 3: Lock Existing Broad Access Behind Strict Groups

**Files:**
- Create: `custom/am_employee_role_import/security/strict_acl_overrides.xml`
- Create: `custom/am_employee_role_import/security/ir.model.access.csv`

- [ ] **Step 1: Update broad ACL records to stricter groups**

Use XML to update existing ACL records that are too broad for strict mode.

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <data noupdate="0">
        <!-- Customer Voice currently has empty group ACLs. Restrict to Customer Voice role. -->
        <record id="am_customer_voice.access_am_customer_voice" model="ir.model.access">
            <field name="group_id" ref="am_employee_role_import.group_customer_voice_user"/>
            <field name="perm_read" eval="1"/>
            <field name="perm_write" eval="1"/>
            <field name="perm_create" eval="1"/>
            <field name="perm_unlink" eval="0"/>
        </record>
        <record id="am_customer_voice.access_voice_subject_read" model="ir.model.access">
            <field name="group_id" ref="am_employee_role_import.group_customer_voice_user"/>
            <field name="perm_read" eval="1"/>
            <field name="perm_write" eval="0"/>
            <field name="perm_create" eval="0"/>
            <field name="perm_unlink" eval="0"/>
        </record>

        <!-- Performance reports should no longer be globally visible to every internal user. -->
        <record id="am_sale_commission.access_staff_commission_line_all" model="ir.model.access">
            <field name="group_id" ref="am_employee_role_import.group_staff_performance_viewer"/>
            <field name="perm_read" eval="1"/>
            <field name="perm_write" eval="0"/>
            <field name="perm_create" eval="0"/>
            <field name="perm_unlink" eval="0"/>
        </record>
        <record id="am_sale_commission.access_emloyee_target_user" model="ir.model.access">
            <field name="group_id" ref="am_employee_role_import.group_staff_performance_viewer"/>
            <field name="perm_read" eval="1"/>
            <field name="perm_write" eval="0"/>
            <field name="perm_create" eval="0"/>
            <field name="perm_unlink" eval="0"/>
        </record>
        <record id="am_sale_commission.access_employee_target_line_user" model="ir.model.access">
            <field name="group_id" ref="am_employee_role_import.group_staff_performance_viewer"/>
            <field name="perm_read" eval="1"/>
            <field name="perm_write" eval="0"/>
            <field name="perm_create" eval="0"/>
            <field name="perm_unlink" eval="0"/>
        </record>

        <!-- Business reports should be intentionally granted, not inherited by all internal users. -->
        <record id="am_business_report.access_daily_sales_report_user" model="ir.model.access">
            <field name="group_id" ref="am_employee_role_import.group_sales_reporting_viewer"/>
        </record>
        <record id="am_business_report.access_business_report_sales_ranking_user" model="ir.model.access">
            <field name="group_id" ref="am_employee_role_import.group_staff_performance_viewer"/>
        </record>
        <record id="am_business_report.access_business_report_class_attendance_user" model="ir.model.access">
            <field name="group_id" ref="am_employee_role_import.group_class_attendance_viewer"/>
        </record>
        <record id="am_business_report.access_business_report_instructor_attendance_user" model="ir.model.access">
            <field name="group_id" ref="am_employee_role_import.group_class_attendance_viewer"/>
        </record>
        <record id="am_business_report.access_instructor_fee_report_user" model="ir.model.access">
            <field name="group_id" ref="am_employee_role_import.group_class_attendance_viewer"/>
        </record>
        <record id="am_business_report.access_instructor_fee_report_line_user" model="ir.model.access">
            <field name="group_id" ref="am_employee_role_import.group_class_attendance_viewer"/>
        </record>
    </data>
</odoo>
```

- [ ] **Step 2: Add new ACLs for member and stock-balance read paths**

```csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
access_res_partner_member_viewer,res.partner member viewer,base.model_res_partner,group_member_viewer,1,0,0,0
access_service_package_member_viewer,service.package member viewer,am_operation.model_service_package,group_member_viewer,1,0,0,0
access_credit_package_member_viewer,credit.package member viewer,am_operation.model_credit_package,group_member_viewer,1,0,0,0
access_package_usage_member_viewer,package.usage member viewer,am_operation.model_package_usage,group_member_viewer,1,0,0,0
access_sale_order_member_viewer,sale.order member viewer,sale.model_sale_order,group_member_viewer,1,0,0,0
access_account_move_invoice_creator,account.move invoice creator,account.model_account_move,group_invoice_creator,1,1,1,0
access_account_move_line_invoice_creator,account.move.line invoice creator,account.model_account_move_line,group_invoice_creator,1,1,1,0
access_stock_quant_balance_viewer,stock.quant balance viewer,stock.model_stock_quant,group_stock_balance_viewer,1,0,0,0
access_stock_location_balance_viewer,stock.location balance viewer,stock.model_stock_location,group_stock_balance_viewer,1,0,0,0
access_stock_warehouse_balance_viewer,stock.warehouse balance viewer,stock.model_stock_warehouse,group_stock_balance_viewer,1,0,0,0
access_product_product_balance_viewer,product.product balance viewer,product.model_product_product,group_stock_balance_viewer,1,0,0,0
access_product_template_balance_viewer,product.template balance viewer,product.model_product_template,group_stock_balance_viewer,1,0,0,0
access_hr_employee_viewer,hr.employee viewer,hr.model_hr_employee,group_employee_viewer,1,0,0,0
access_hr_employee_public_viewer,hr.employee.public viewer,hr.model_hr_employee_public,group_employee_viewer,1,0,0,0
access_master_schedule_manager,master.schedule manager,am_fitness.model_master_schedule,group_master_schedule_manager,1,1,1,0
```

- [ ] **Step 3: Upgrade and verify ACL records**

Run:

```bash
docker compose -f docker/amore/docker-compose.yml run --rm web odoo -c /etc/odoo/odoo.conf -d 140526-amore-live -u am_employee_role_import --stop-after-init
```

Expected: no missing external ID errors. If an XML ID differs, correct only that ID and rerun.

- [ ] **Step 4: Commit**

```bash
git add custom/am_employee_role_import/security
git commit -m "Restrict broad Amore ACLs to imported role groups"
```

---

### Task 4: Restrict Menus and Actions to Strict Groups

**Files:**
- Create: `custom/am_employee_role_import/views/menu_access.xml`

- [ ] **Step 1: Add strict menu visibility records**

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <!-- Members -->
    <record id="am_partner_ui.menu_partner_ui_root" model="ir.ui.menu">
        <field name="groups_id" eval="[(6, 0, [
            ref('am_employee_role_import.group_member_viewer'),
            ref('am_master.group_customer_service'),
            ref('am_operation.group_sales'),
            ref('am_master.group_supervisor'),
            ref('am_master.group_spa_mship_manager'),
            ref('am_master.group_branch_manager'),
            ref('am_master.group_area_manager'),
            ref('am_master.group_admin'),
            ref('base.group_system')
        ])]"/>
    </record>

    <!-- Reporting -->
    <record id="am_business_report.menu_sales_dashboard_root" model="ir.ui.menu">
        <field name="groups_id" eval="[(6, 0, [
            ref('am_employee_role_import.group_sales_reporting_viewer'),
            ref('am_employee_role_import.group_class_attendance_viewer'),
            ref('am_employee_role_import.group_staff_performance_viewer'),
            ref('am_master.group_branch_manager'),
            ref('am_master.group_area_manager'),
            ref('am_master.group_admin'),
            ref('base.group_system')
        ])]"/>
    </record>
    <record id="am_business_report.menu_business_reports_root" model="ir.ui.menu">
        <field name="groups_id" eval="[(6, 0, [
            ref('am_employee_role_import.group_sales_reporting_viewer'),
            ref('am_master.group_branch_manager'),
            ref('am_master.group_area_manager'),
            ref('am_master.group_admin'),
            ref('base.group_system')
        ])]"/>
    </record>
    <record id="am_business_report.menu_attendance_reports_root" model="ir.ui.menu">
        <field name="groups_id" eval="[(6, 0, [
            ref('am_employee_role_import.group_class_attendance_viewer'),
            ref('am_master.group_branch_manager'),
            ref('am_master.group_area_manager'),
            ref('am_master.group_admin'),
            ref('base.group_system')
        ])]"/>
    </record>
    <record id="am_business_report.menu_business_data_root" model="ir.ui.menu">
        <field name="groups_id" eval="[(6, 0, [
            ref('am_employee_role_import.group_sales_reporting_viewer'),
            ref('am_employee_role_import.group_class_attendance_viewer'),
            ref('am_employee_role_import.group_staff_performance_viewer'),
            ref('base.group_system')
        ])]"/>
    </record>

    <!-- Performance -->
    <record id="am_sale_commission.menu_commission_master" model="ir.ui.menu">
        <field name="groups_id" eval="[(6, 0, [
            ref('am_employee_role_import.group_staff_performance_viewer'),
            ref('am_master.group_supervisor'),
            ref('am_master.group_spa_mship_manager'),
            ref('am_master.group_branch_manager'),
            ref('am_master.group_area_manager'),
            ref('am_master.group_admin'),
            ref('base.group_system')
        ])]"/>
    </record>

    <!-- Employees -->
    <record id="hr.menu_hr_root" model="ir.ui.menu">
        <field name="groups_id" eval="[(6, 0, [
            ref('am_employee_role_import.group_employee_viewer'),
            ref('hr.group_hr_user'),
            ref('hr.group_hr_manager'),
            ref('am_master.group_admin'),
            ref('base.group_system')
        ])]"/>
    </record>

    <!-- Customer Voice -->
    <record id="am_customer_voice.menu_am_customer_voice_root" model="ir.ui.menu">
        <field name="groups_id" eval="[(6, 0, [
            ref('am_employee_role_import.group_customer_voice_user'),
            ref('am_master.group_admin'),
            ref('base.group_system')
        ])]"/>
    </record>

    <!-- Master schedule manager keeps the relevant Fitness configuration entry visible. -->
    <record id="am_fitness.menu_master_schedule" model="ir.ui.menu">
        <field name="groups_id" eval="[(6, 0, [
            ref('am_employee_role_import.group_master_schedule_manager'),
            ref('am_master.group_admin'),
            ref('base.group_system')
        ])]"/>
    </record>
</odoo>
```

- [ ] **Step 2: Add a readonly stock balance menu if no existing safe menu exists**

In the same XML file, add:

```xml
<record id="action_stock_balance_readonly" model="ir.actions.act_window">
    <field name="name">Stock Balance</field>
    <field name="res_model">stock.quant</field>
    <field name="view_mode">tree,pivot,graph</field>
    <field name="domain">[('location_id.usage', '=', 'internal')]</field>
    <field name="context">{'search_default_internal_loc': 1}</field>
</record>

<menuitem id="menu_stock_balance_readonly_root"
          name="Stock Balance"
          sequence="31"
          groups="am_employee_role_import.group_stock_balance_viewer,stock.group_stock_user,base.group_system"/>

<menuitem id="menu_stock_balance_readonly"
          name="Stock Balance"
          parent="menu_stock_balance_readonly_root"
          action="action_stock_balance_readonly"
          sequence="10"
          groups="am_employee_role_import.group_stock_balance_viewer,stock.group_stock_user,base.group_system"/>
```

- [ ] **Step 3: Upgrade and manually inspect menu access for one test user per new role**

Run:

```bash
docker compose -f docker/amore/docker-compose.yml run --rm web odoo -c /etc/odoo/odoo.conf -d 140526-amore-live -u am_employee_role_import --stop-after-init
```

Expected: no menu external ID errors. If `am_fitness.menu_master_schedule` is not the exact ID, replace it with the actual master schedule menu XML ID from `custom/am_fitness/views/master_schedule.xml`.

- [ ] **Step 4: Commit**

```bash
git add custom/am_employee_role_import/views/menu_access.xml
git commit -m "Apply strict menu visibility for imported employee roles"
```

---

### Task 5: Implement Dependency-Free Excel Parsing

**Files:**
- Create: `custom/am_employee_role_import/models/employee_role_importer.py`

- [ ] **Step 1: Add parser and normalization helpers**

```python
# -*- coding: utf-8 -*-

import base64
import csv
import io
import re
import zipfile
from xml.etree import ElementTree

from odoo import api, fields, models


XML_NS = {
    "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
}


class EmployeeRoleImporter(models.AbstractModel):
    _name = "am.employee.role.importer"
    _description = "Amore Employee Role Importer"

    REQUIRED_COLUMNS = ["nEmployeeID", "strEmployeeName", "strBranchCode", "Role"]

    ROLE_GROUP_XMLIDS = {
        "Therapist": ["base.group_user", "am_master.group_wellness_therapist"],
        "Sale Consultant": ["base.group_user", "am_operation.group_sales", "am_view_access.cap_member_create"],
        "Customer Service": ["base.group_user", "am_master.group_customer_service", "am_view_access.cap_member_create"],
        "Supervisor": [
            "base.group_user",
            "am_master.group_supervisor",
            "am_view_access.cap_member_create",
            "am_view_access.cap_pos_commission_lock_month",
        ],
        "Spa Service Manager": [
            "base.group_user",
            "am_master.group_spa_mship_manager",
            "am_view_access.cap_member_create",
            "am_view_access.cap_member_update_sensitive",
            "am_view_access.cap_nric_update",
            "am_view_access.cap_pos_commission_lock_month",
        ],
        "Membership  Manager": [
            "base.group_user",
            "am_master.group_spa_mship_manager",
            "am_view_access.cap_member_create",
            "am_view_access.cap_member_update_sensitive",
            "am_view_access.cap_nric_update",
            "am_view_access.cap_pos_commission_lock_month",
        ],
        "Branch Manager": [
            "base.group_user",
            "am_master.group_branch_manager",
            "am_view_access.cap_member_create",
            "am_view_access.cap_member_update_sensitive",
            "am_view_access.cap_nric_update",
            "am_view_access.cap_locker_block_update_transfer",
            "am_view_access.cap_pos_commission_lock_month",
            "am_view_access.cap_fitness_booking_override",
            "am_view_access.cap_class_booking_manage",
            "am_view_access.cap_package_extension_manage",
        ],
        "Area Manager": [
            "base.group_user",
            "am_master.group_area_manager",
            "am_view_access.cap_member_create",
            "am_view_access.cap_member_update_sensitive",
            "am_view_access.cap_nric_update",
            "am_view_access.cap_locker_block_update_transfer",
            "am_view_access.cap_pos_commission_lock_month",
            "am_view_access.cap_fitness_booking_override",
            "am_view_access.cap_class_booking_manage",
            "am_view_access.cap_package_extension_manage",
        ],
        "Admin": ["base.group_user", "am_master.group_admin", "base.group_system"],
        "Member": ["base.group_user", "am_employee_role_import.group_member_viewer"],
        "Sales reporting/ Member/ View Stock Balance": [
            "base.group_user",
            "am_employee_role_import.group_member_viewer",
            "am_employee_role_import.group_sales_reporting_viewer",
            "am_employee_role_import.group_stock_balance_viewer",
        ],
        "Employee/Performance": [
            "base.group_user",
            "am_employee_role_import.group_employee_viewer",
            "am_employee_role_import.group_staff_performance_viewer",
        ],
        "Inventory": ["base.group_user", "stock.group_stock_user", "am_stock_request.group_stock_request_user"],
        "Member/ Customer Voice": [
            "base.group_user",
            "am_employee_role_import.group_member_viewer",
            "am_employee_role_import.group_customer_voice_user",
            "am_employee_role_import.group_invoice_creator",
        ],
        "View stock Balance, class attendance report Master Class Schedule Set up": [
            "base.group_user",
            "am_employee_role_import.group_stock_balance_viewer",
            "am_employee_role_import.group_class_attendance_viewer",
            "am_employee_role_import.group_master_schedule_manager",
        ],
        "View Class attendance report, Staff performance": [
            "base.group_user",
            "am_employee_role_import.group_class_attendance_viewer",
            "am_employee_role_import.group_staff_performance_viewer",
        ],
    }

    def _normalize_text(self, value):
        return re.sub(r"\s+", " ", str(value or "").strip())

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

    def _employee_role_rows_from_xlsx(self, path):
        with zipfile.ZipFile(path) as archive:
            shared_strings = self._read_shared_strings(archive)
            workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
            rels = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
            rel_targets = {
                rel.attrib["Id"]: rel.attrib["Target"]
                for rel in rels.findall("rel:Relationship", XML_NS)
            }
            sheet_path = None
            for sheet in workbook.findall("main:sheets/main:sheet", XML_NS):
                if sheet.attrib.get("name") == "Employee role":
                    rel_id = sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
                    sheet_path = "xl/%s" % rel_targets[rel_id].lstrip("/")
                    break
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
```

- [ ] **Step 2: Run syntax validation**

Run:

```bash
python3 -m py_compile custom/am_employee_role_import/models/employee_role_importer.py
```

Expected: command exits `0`.

- [ ] **Step 3: Commit**

```bash
git add custom/am_employee_role_import/models/employee_role_importer.py
git commit -m "Add dependency-free employee role workbook parser"
```

---

### Task 6: Implement User Import and Error Report

**Files:**
- Modify: `custom/am_employee_role_import/models/employee_role_importer.py`
- Create: `custom/am_employee_role_import/scripts/import_employee_roles.py`

- [ ] **Step 1: Add group resolution and import logic**

Append these methods to `EmployeeRoleImporter`:

```python
    def _groups_for_role(self, role):
        normalized_role = self._normalize_text(role)
        xmlids = self.ROLE_GROUP_XMLIDS.get(normalized_role)
        if not xmlids:
            return False, ["Unknown role: %s" % normalized_role]
        groups = self.env["res.groups"]
        errors = []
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
```

- [ ] **Step 2: Add Odoo shell script**

```python
# custom/am_employee_role_import/scripts/import_employee_roles.py
# Usage:
#   odoo shell -c /etc/odoo/odoo.conf -d DB < /mnt/client/custom/am_employee_role_import/scripts/import_employee_roles.py

path = "/Users/jordan/Downloads/Employee role (1).xlsx"
result = env["am.employee.role.importer"].sudo().import_employee_roles(path)
print("Created: %s" % result["created"])
print("Updated: %s" % result["updated"])
print("Skipped: %s" % result["skipped"])
print(result["errors_csv"])
```

- [ ] **Step 3: Run syntax validation**

Run:

```bash
python3 -m py_compile custom/am_employee_role_import/models/employee_role_importer.py custom/am_employee_role_import/scripts/import_employee_roles.py
```

Expected: command exits `0`.

- [ ] **Step 4: Commit**

```bash
git add custom/am_employee_role_import/models/employee_role_importer.py custom/am_employee_role_import/scripts/import_employee_roles.py
git commit -m "Implement employee role user import with error report"
```

---

### Task 7: Add Regression Tests

**Files:**
- Modify: `custom/am_unit_test/__manifest__.py`
- Create: `custom/am_unit_test/tests/test_employee_role_import.py`

- [ ] **Step 1: Add test dependency**

In `custom/am_unit_test/__manifest__.py`, add:

```python
"am_employee_role_import",
```

inside the `depends` list.

- [ ] **Step 2: Add importer tests**

```python
# -*- coding: utf-8 -*-

import os
import tempfile
import zipfile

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
        archive.writestr("[Content_Types].xml", """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
</Types>""")
        archive.writestr("xl/workbook.xml", """<?xml version="1.0" encoding="UTF-8"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<sheets><sheet name="Employee role" sheetId="1" r:id="rId1"/></sheets></workbook>""")
        archive.writestr("xl/_rels/workbook.xml.rels", """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
</Relationships>""")
        archive.writestr("xl/sharedStrings.xml", """<?xml version="1.0" encoding="UTF-8"?>
<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">%s</sst>""" % "".join(
            "<si><t>%s</t></si>" % value for value in shared
        ))
        archive.writestr("xl/worksheets/sheet1.xml", """<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>%s</sheetData></worksheet>""" % "".join(row_xml))


@tagged("post_install", "-at_install", "am_unit_test")
class TestEmployeeRoleImport(AmUnitTestCase):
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
        self.assertEqual(user.company_id, self.company)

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
```

- [ ] **Step 3: Run targeted tests**

Run:

```bash
docker compose -f docker/amore/docker-compose.yml run --rm web odoo -c /etc/odoo/odoo.conf -d 140526-amore-live -i am_unit_test --test-tags /am_unit_test --stop-after-init
```

Expected: the new `TestEmployeeRoleImport` tests pass.

- [ ] **Step 4: Commit**

```bash
git add custom/am_unit_test/__manifest__.py custom/am_unit_test/tests/test_employee_role_import.py
git commit -m "Cover employee role import behavior"
```

---

### Task 8: Dry-Run the Real Excel and Capture Error Report

**Files:**
- No source changes unless the dry-run exposes a confirmed bug.

- [ ] **Step 1: Copy the workbook into the container-visible client path if needed**

Run:

```bash
cp "/Users/jordan/Downloads/Employee role (1).xlsx" "/Users/jordan/Alitec/docker/odoo16/repo/amore/Employee role (1).xlsx"
```

- [ ] **Step 2: Adjust script path for container execution**

In `custom/am_employee_role_import/scripts/import_employee_roles.py`, temporarily set:

```python
path = "/mnt/client/Employee role (1).xlsx"
```

- [ ] **Step 3: Run importer in Odoo shell**

Run:

```bash
docker compose -f docker/amore/docker-compose.yml run --rm web odoo shell -c /etc/odoo/odoo.conf -d 140526-amore-live < repo/amore/custom/am_employee_role_import/scripts/import_employee_roles.py
```

Expected:

```text
Created: <number>
Updated: <number>
Skipped: <number>
row,staff_id,name,branch_code,role,reason
...
```

- [ ] **Step 4: Review skipped rows**

Confirm every skipped row has one of these reasons:

```text
Employee not found by Staff ID
Multiple employees found by Staff ID
Branch company not found
Unknown role: <role>
Missing group XML ID: <xmlid>
User login already exists
```

- [ ] **Step 5: Revert only the temporary script path change**

Restore:

```python
path = "/Users/jordan/Downloads/Employee role (1).xlsx"
```

- [ ] **Step 6: Commit any bug fixes from dry-run**

```bash
git add custom/am_employee_role_import custom/am_unit_test
git commit -m "Stabilize employee role import dry run"
```

Skip the commit if no source changes were made.

---

### Task 9: Final Verification

**Files:**
- No planned source changes.

- [ ] **Step 1: Run module upgrade**

```bash
docker compose -f docker/amore/docker-compose.yml run --rm web odoo -c /etc/odoo/odoo.conf -d 140526-amore-live -u am_employee_role_import --stop-after-init
```

Expected: upgrade completes.

- [ ] **Step 2: Run targeted tests**

```bash
docker compose -f docker/amore/docker-compose.yml run --rm web odoo -c /etc/odoo/odoo.conf -d 140526-amore-live -i am_unit_test --test-tags /am_unit_test --stop-after-init
```

Expected: all Amore unit tests pass, including `TestEmployeeRoleImport`.

- [ ] **Step 3: Manually verify role access with sample users**

Create or reuse one imported user for each of these roles and verify:

```text
Member: can open Members, cannot create members, cannot see Reporting, Inventory, Performance, Employees.
Sales reporting/ Member/ View Stock Balance: can open Members, Revenue Reports, Stock Balance; cannot edit stock.
Employee/Performance: can open Employees and Performance; no Inventory.
Inventory: can open Inventory and Stock Requests/Sends.
Member/ Customer Voice: can open Members, Customer Voice, and invoice flow.
Stock balance/class attendance/master schedule: can open Stock Balance, Attendance Reports, and Master Schedule.
Class attendance/staff performance: can open Attendance Reports and Performance.
Admin: has Amore Administrator and Settings access.
```

- [ ] **Step 4: Final commit**

```bash
git status --short
git add custom/am_employee_role_import custom/am_unit_test
git commit -m "Enforce imported employee role access"
```

Use the repository Lore commit protocol in the final implementation commit body.

---

## Self-Review

- Spec coverage: All user decisions are represented: ignored `Sheet1`, Staff ID linkage, skip/error report, `login = name`, `password = staff_id`, Admin gets both groups, branch company assignment, and strict custom roles.
- Placeholder scan: No unresolved placeholder or deferred implementation requirements remain.
- Type consistency: The importer model is consistently named `am.employee.role.importer`; the addon is consistently `am_employee_role_import`; role XML IDs match the role matrix.
- Main implementation risk: changing existing `base.group_user` ACLs can affect current users. This is intentional for strict access, but must be validated carefully with existing common roles before production deployment.
