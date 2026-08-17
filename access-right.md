# Amore access rights (Odoo 16)

This document describes how access control is implemented across **Amore** custom modules: role groups, the **`am_view_access`** capability matrix, UI inheritance, Python checks, and how to extend or grant exceptions.

---

## 1. Layers of control (Odoo model)

| Layer | What it does | Where in Amore |
|--------|----------------|----------------|
| **`res.groups`** | Users belong to groups; groups can imply other groups | `am_master`, `am_operation`, `am_view_access` |
| **`ir.model.access`** (CSV/XML) | Model-level CRUD per group | Each module under `security/ir.model.access.csv` |
| **`ir.rule`** (record rules) | Row-level read/write per model | e.g. `am_master/security/locker_branch_rule.xml`, module-specific `ir_rule.xml` |
| **View / menu `groups=`** | Hide buttons, fields, menus | Base views + inherited views in **`am_view_access`** (xpath) |
| **`has_group()` in Python** | Server-side gate (RPC, wizards, overrides) | Fitness, locker, commission, personal trainer, partner wizard, etc. |

All of these can be combined. **UI-only** restrictions are not enough if the same action can be called via RPC: use **Python** and/or **ACL** where it matters.

### 1.1 When to add special control (PDF / policy rule)

Use the **[Odoo Access Right.pdf](Odoo%20Access%20Right.pdf)** (or the same business rule) as the guide:

- **Not all job roles may perform the action** (matrix shows **Not granted** for some columns, **Granted** only for higher or specific roles) → you need **special control**: an **`am_view_access.cap_*`** group (or an equivalent explicit gate), plus **views / menus / `ir.model.access` / `ir.rule` / `has_group()`** so RPC cannot bypass the UI.
- **Everyone who should use that part of the app may perform it the same way** (same “granted” pattern across those roles, or it is purely “can open menu / read model”) → **do not** duplicate a PDF row as its own capability unless you want an extra manual override. **Job groups + ACL + record rules + menu visibility** are usually enough.

**Exceptions:** One-off users (§7) still get an extra capability **without** using a job template. **Defaults from the PDF** for normal roles live on **archived user templates** in **`default_user_template.xml`** (explicit `groups_id`); duplicate a template instead of ticking every cap by hand.

You do **not** need a separate `cap_*` for every PDF line—only where the matrix says access is **role-dependent** in a way your existing groups cannot express cleanly.

---

## 2. Application category and job roles (`am_master` / `am_operation`)

**Design goal:** match the **Odoo Access Right** style: **job titles** and **sensitive actions** are mostly **independent toggles** on **Users → Access Rights**, so access can be **edited manually** per user without forcing one linear “career ladder” role.

**Category:** [`module_category_amore`](custom/am_master/security/amore_access.xml) — section **Amore** on the user form.

**Job roles** ([`amore_roles.xml`](custom/am_master/security/amore_roles.xml)): Wellness Therapist, Customer Service, Supervisor, and Spa / Membership Manager each imply **`base.group_user` only**, so they appear as **separate checkboxes**.

**Sales:** canonical group **`am_operation.group_sales`** (“Amore Sales Consultant”) in [`custom/am_operation/security/amore_group.xml`](custom/am_operation/security/amore_group.xml) — implies **`base.group_user`** and **`sales_team.group_sale_salesman_all_leads`**.

**Managers** ([`amore_access.xml`](custom/am_master/security/amore_access.xml)):

- **Branch Manager** → `base.group_user`
- **Area Manager** → Branch Manager
- **Administrator** → `base.group_user` + Area Manager; extended in `am_operation` to also imply **`am_operation.group_sales`** so admins keep sales scope without ticking Sales separately.

**Wellness bootstrap:** [`custom/am_wellness/security/amore_group.xml`](custom/am_wellness/security/amore_group.xml) extends `am_master.group_wellness_therapist` for root/admin only.

Fine-grained rights live in **`am_view_access`** as **Amore Capabilities** (§3). They are **not** implied from job groups (`role_capability_wiring.xml` is empty). **PDF-aligned defaults** are applied only on the archived **user templates** in [`data/default_user_template.xml`](custom/am_view_access/data/default_user_template.xml); duplicate a template to create a real user with the same caps, or tick capabilities manually.

---

## 3. Capability matrix module (`am_view_access`)

**Module:** [`custom/am_view_access/`](custom/am_view_access/)

**Purpose:** Technical **capability** groups for actions where **not all roles may proceed** (see §1.1), **view/menu** changes via **xpath**, and **archived user templates** that carry PDF-aligned capability sets (explicit `groups_id`, not `implied_ids` on job groups).

**Install:** The database should have **`am_view_access` installed** wherever those capabilities and inherited views are required. If it is missing, capability XML IDs do not exist; Python often uses `ref(..., raise_if_not_found=False)` and skips checks.

### 3.1 Capability groups (technical)

**File:** [`custom/am_view_access/security/capability_groups.xml`](custom/am_view_access/security/capability_groups.xml)

Category: **`am_view_access.module_category_amore_capabilities`** (“Amore Capabilities”).

| XML ID | Purpose |
|--------|---------|
| `am_view_access.cap_member_create` | Create member via `wiz.partner.create` wizard |
| `am_view_access.cap_member_update_sensitive` | Sensitive fields on member update wizard |
| `am_view_access.cap_nric_update` | NRIC/FIN wizard field + confirm button |
| `am_view_access.cap_locker_block_update_transfer` | Locker “blocked” field / transfer-style access |
| `am_view_access.cap_pos_commission_lock_month` | POS commission line behaviour when month is locked |
| `am_view_access.cap_fitness_booking_override` | Fitness / PT booking authentication override (alongside branch manager) |
| `am_view_access.cap_class_booking_manage` | Class booking cancel / reset header buttons |
| `am_view_access.cap_package_extension_manage` | **Package extension** (PDF: Fitness “Extension” + Customer Packages “Package Extension – New, approval, cancel & reject”): create/write/unlink on `package.extension`, manual extension wizard, workflow buttons; see [`security/ir.model.access.csv`](custom/am_view_access/security/ir.model.access.csv) (package extension rows) and [`views/am_package_extension_access_views.xml`](custom/am_view_access/views/am_package_extension_access_views.xml) |

### 3.2 Capability defaults (templates, not group inheritance)

**File:** [`custom/am_view_access/security/role_capability_wiring.xml`](custom/am_view_access/security/role_capability_wiring.xml) — **empty on purpose.** Job groups do **not** auto-imply capabilities.

**File:** [`custom/am_view_access/data/default_user_template.xml`](custom/am_view_access/data/default_user_template.xml) — archived `(Template) …` users with **`groups_id`** = `base.group_user` + one Amore job group + **explicit** `am_view_access.cap_*` list derived from **[Odoo Access Right.pdf](Odoo%20Access%20Right.pdf)** (same 7 columns as the PDF: Therapist … Area Manager).

| Template (job group) | Capabilities on template (`groups_id`) |
|----------------------|----------------------------------------|
| Therapist | *(none — PDF denies member create / sensitive / NRIC / locker / POS month / fitness override / class / extension for this column)* |
| Customer Service | `cap_member_create` |
| Sale Consultant | `cap_member_create` |
| Supervisor | `cap_member_create`, `cap_pos_commission_lock_month` |
| Spa / Membership Manager | `cap_member_create`, `cap_member_update_sensitive`, `cap_nric_update`, `cap_pos_commission_lock_month` |
| Branch Manager | **All eight** caps |
| Area Manager | **All eight** caps |

Staff created **without** duplicating a template get **job groups only** until you tick capabilities (or duplicate a template).

To add more PDF-backed caps later: extend **`capability_groups.xml`**, gate code/views, then extend **`default_user_template.xml`** (and this table in the doc).

**Note:** After changes, upgrade **`am_view_access`** (and run `_update_user_groups_view()` if the Users form looks stale — §6). Existing DBs may still have old `implied_ids` links on `res.groups` from earlier versions until cleaned once.

### 3.3 View and menu inheritance (xpath)

**Manifest data:** [`custom/am_view_access/__manifest__.py`](custom/am_view_access/__manifest__.py)

| File | Target |
|------|--------|
| `views/am_partner_wiz_member_update_views.xml` | Member update wizard — sensitive fields → `cap_member_update_sensitive` |
| `views/am_master_wiz_update_nric_views.xml` | NRIC wizard → `cap_nric_update` |
| `views/am_partner_wiz_partner_create_views.xml` | Partner create wizard — **Create** button → `cap_member_create` |
| `views/am_locker_wiz_update_member_locker_views.xml` | Locker wizard — `blocked` field → `cap_locker_block_update_transfer` |
| `views/am_fitness_class_booking_views.xml` | Class booking form — cancel/reset → `cap_class_booking_manage` |
| `views/am_sale_ui_menu_views.xml` | POS Orders menu groups |
| `views/am_wellness_menu_views.xml` | Wellness root menu groups |
| `views/am_package_extension_access_views.xml` | `package.extension` header / fitness buttons, manual extension wizard footer, partner Extension entry points → `cap_package_extension_manage` |

Base definitions of sensitive `groups=` were removed from some base views so access is **centralised** in `am_view_access` (see locker / partner / fitness base files as applicable).

---

## 4. Python enforcement (examples)

These complement XML; they use **`has_group('am_view_access.<capability>')`** and/or **`ref(..., raise_if_not_found=False)`** so behaviour degrades safely if `am_view_access` is not installed.

| Area | File (under `custom/`) |
|------|-------------------------|
| Partner create wizard | `am_partner_ui/wizard/wiz_partner_create.py` — `create_partner()` checks `cap_member_create` |
| Locker wizard defaults | `am_locker/wizards/wiz_update_member_locker.py` — branch manager or `cap_locker_block_update_transfer` |
| Commission line UI | `am_sale_commission/models/sale.py` — branch / system / `cap_pos_commission_lock_month` |
| Fitness booking auth | `am_fitness/wizards/wiz_booking_forfeited_authenticate.py`, `wiz_trainer_registration_authenticate.py` — `_auth_override_user` helper |
| PT booking | `am_personal_trainer/wizards/wiz_edit_authentication.py`, `am_personal_trainer/models/trainer_booking.py` |

**Pattern:** Prefer a **capability** group for “who may do X” when multiple job roles need the same server check. Use **`or user.has_group('am_master.group_branch_manager')`** only when you intentionally keep legacy behaviour.

---

## 5. “Create New Member” (concrete path)

1. **Capability:** `am_view_access.cap_member_create` (defaults on templates per §3.2; otherwise assign on the user).
2. **Wizard button:** Inherited view sets `groups` on **`create_partner`** — `am_view_access/views/am_partner_wiz_partner_create_views.xml`.
3. **Server:** `am_partner_ui/wizard/wiz_partner_create.py` — `create_partner()` raises `AccessError` if the capability group exists and the user lacks it.
4. **Entry point:** `am_partner_ui/views/partner_view.xml` — **“New Member”** (`button_new_partner`) has **no** `groups=`; users without `cap_member_create` can still open the wizard but cannot confirm (unless other code paths create partners). Tighten by adding the same `groups` on that button via **`am_view_access`** xpath if required.

**Model ACL:** `am_partner_ui/security/ir.model.access.csv` grants `wiz.partner.create` to **all** users (empty group column); real control is **capability + Python** above.

---

## 6. `res.users` form: Amore groups without debug mode

Odoo 16 hides **boolean-style** application groups behind `groups="base.group_no_one"` in the auto-generated `base.user_groups_view`.

**File:** [`custom/am_master/models/res_groups.py`](custom/am_master/models/res_groups.py)

- Extends `_update_user_groups_view()` to strip `groups="base.group_no_one"` only from the `<group>` that has **both** `groups="base.group_no_one"` and **`attrs`** (the boolean block), not the User Type row.

**Hook:** [`custom/am_master/__init__.py`](custom/am_master/__init__.py) — `post_init_hook` calls `_update_user_groups_view()` after install.

After **upgrading** code, trigger a view refresh (e.g. upgrade `am_master`, or run `env['res.groups']._update_user_groups_view()` once in shell) if Amore checkboxes do not appear.

---

## 7. One-off exceptions (single user needs extra power)

Do **not** put the exception on the **Supervisor** group’s `implied_ids` (every supervisor would get it).

Instead:

1. Add a new **`res.groups`** record in **`am_view_access/security/capability_groups.xml`** (e.g. `cap_supervisor_extra_member_update`).
2. **Do not** add it to job-group `implied_ids` in `role_capability_wiring.xml` (that file stays empty); grant the cap on specific users or add it to the relevant **template** in `default_user_template.xml` if it should follow the PDF for that role.
3. Assign that group **only** to the users who need it (Users form).
4. In **views** / **Python**, allow the action if  
   `user.has_group('…higher_role…') or user.has_group('am_view_access.cap_supervisor_extra_member_update')`  
   (adjust to your rule: AND vs OR).

---

## 8. Other modules still attach to `am_master` groups

Many addons extend **`am_master.group_branch_manager`** (and similar) with extra `implied_ids` — e.g. [`custom/am_stock_request/security/am_stock_request_groups.xml`](custom/am_stock_request/security/am_stock_request_groups.xml).

Feature modules also use **`groups=`** in their own XML and **`ir.model.access.csv`** pointing at `am_master.*` or `am_operation.*`. Those are **orthogonal** to `am_view_access`; the capability layer is an **additional** matrix on top.

---

## 9. Operational checklist

1. Install/upgrade **`am_master`**, **`am_operation`**, then **`am_view_access`** on each database.
2. **User templates:** [`data/default_user_template.xml`](custom/am_view_access/data/default_user_template.xml) — search login **`amore_tpl`** or inactive users; **Duplicate** for PDF-aligned job + capabilities. Other users: assign job groups and capabilities manually (no automatic inheritance from job groups).
3. If Amore checkboxes are missing on Users, run **`_update_user_groups_view()`** once (see §6).
4. For new sensitive actions: add a **capability** in **`capability_groups.xml`** → gate views/Python → extend **`default_user_template.xml`** (and §3.2 table) for PDF defaults on templates.

---

## 10. Reference paths (repo root `odoo16/repo/amore/`)

- Master roles & category: `custom/am_master/security/amore_access.xml`, `amore_roles.xml`
- Sales group + admin implies sales: `custom/am_operation/security/amore_group.xml`
- Capabilities + templates + view inherits: `custom/am_view_access/`
- User-form visibility patch: `custom/am_master/models/res_groups.py`
- Partner create / update wizards: `custom/am_partner_ui/wizard/`

This file is descriptive; behaviour is defined by the XML/Python in those paths.
