# Amore Commission System — Codebase Overview

## Directory Structure

Three main commission-related modules:

1. **am_sale_commission** — Core commission calculation and management
2. **am_sale_commission_payment** — Commission payment integration
3. **am_sale_commission_payroll** — Commission payroll integration (currently disabled)

---

## 1. Core Module: `am_sale_commission`

### Models

#### `commission.config`
**File:** `custom/am_sale_commission/models/commission_config.py`

Stores commission configuration ranges.

| Field | Type | Description |
|-------|------|-------------|
| `name` | Char | Configuration code name |
| `range_minimum` | Float | Minimum amount for the range |
| `range_maximum` | Float | Maximum amount for the range |
| `value_percent` | Float | Commission percentage for this range |

**Method:** `get_therapist_commission_from_range(amount)` — returns commission % based on amount.

**Hardcoded config codes:**
- `am_sale_commission.range_sale_referral_spa_01`: 0.5% [0–19,999]
- `am_sale_commission.range_sale_referral_spa_02`: 0.65% [20,000–29,999]
- `am_sale_commission.range_sale_referral_spa_03`: 0.8% [30,000–100,000]
- `am_sale_commission.base_product_commission`: 7%
- `am_sale_commission.additional_product_commission`: 3%

---

#### `commission.report` and `employee.commission`
**File:** `custom/am_sale_commission/models/employee_commission.py`

**`commission.report`**

| Field | Type | Description |
|-------|------|-------------|
| `name` | Char | Report name |
| `company_id` | Many2one → `res.company` | Required |
| `date_from`, `date_to` | Date | Period |
| `commission_ids` | One2many → `employee.commission` | Lines |
| `branch_achievement` | Text | JSON format branch achievement details |

Methods:
- `compute_branch_achievement()` — validates date range and computes branch achievement
- `get_employee(company)` — fetches employees for given company
- `button_compute_commission()` — computes commission for all employees in report
- `button_excel_commission()` — exports commission report to Excel

**`employee.commission`**

| Field | Type | Description |
|-------|------|-------------|
| `employee_id` | Many2one → `hr.employee` | Required |
| `job_id` | Related | Readonly |
| `commission_amount` | Float | |
| `note` | Text | |
| `report_id` | Many2one → `commission.report` | |
| `calculation_detail` | Text | JSON format calculation details |

Methods:
- `compute_employee_commission()` — main calculation dispatcher
- `compute_therapist_commission()` — for therapists/body therapists:
  - Package usage and service commission
  - Additional commission if minimum range achieved and branch target hit
  - Referral commission on spa packages
  - Product sales commission (base + additional if branch wellness product target achieved)
- `_compute_consultant_commission()` — for consultants:
  - Branch wellness/fitness package achievement
  - Base vs achieved commission rates
  - Additional bonus rates for 85%+ and 100%+ branch achievement
  - Shared commission for wellness products if branch achievement < 100%

---

#### `staff.commission.line`
**File:** `custom/am_sale_commission/models/staff_commission_line.py`

| Field | Type | Description |
|-------|------|-------------|
| `sale_line_id` | Many2one → `sale.order.line` | |
| `employee_id` | Many2one → `hr.employee` | |
| `user_id` | Many2one → `res.users` | |
| `currency_id` | Related | From sale line |
| `allocated_amount` | Monetary | Net allocated amount |
| `paid_amount` | Monetary | Amount paid |
| `date` | Date | Computed from order date + SGT offset |
| `order_id` | Many2one → `sale.order` | Computed |
| `sale_type` | Selection | `wellness_product`, `wellness_package`, `fitness_package`, `fitness_product`, `pt_product`, `pt_package` |
| `payment_ids` | Many2many → `account.payment` | |

**Method:** `get_attributed_sale(date_from, date_to, employee_id)` — returns dict of allocated amounts by sale type.

---

#### `sale.order` / `sale.order.line` (inherited)
**File:** `custom/am_sale_commission/models/sale.py`

**`sale.order.line` additions:**

| Field | Type | Description |
|-------|------|-------------|
| `consultant_1_id`, `consultant_2_id` | Many2one → `hr.employee` | |
| `therapist_1_id`, `therapist_2_id` | Many2one → `hr.employee` | |
| `consultant_ids`, `therapist_ids` | Computed Many2many | |
| `show_commission_line_update` | Boolean | Computed |

Methods:
- `action_commission_update()` — opens wizard to update therapist/consultant assignments
- `_create_allocation()` — creates staff commission line allocations

**`sale.order` additions:**

| Field | Type | Description |
|-------|------|-------------|
| `commission_locked` | Boolean | |
| `product_net_amount` | Float | Computed: net after discounts |
| `service_net_amount` | Float | Computed: net after discounts |

Methods:
- `button_commission_lock()` — locks commission and creates commission lines for paid invoices
- `_create_commission_lines()` — creates commission allocations for order lines
- `button_commission_unlock()` — unlocks and removes commission lines
- `update_change_commission()` — cleans up orphaned commission lines
- `compute_commission_amount_paid()` — updates paid amounts on commission lines

---

#### `branch.target` / `branch.target.line`
**File:** `custom/am_sale_commission/models/branch_target.py`

**`branch.target`**

| Field | Type | Description |
|-------|------|-------------|
| `active` | Boolean | |
| `name` | Char | Code |
| `note` | Text | Description |
| `company_id` | Many2one → `res.company` | |
| `percent` | Float | Commission percent |
| `year` | Integer | |
| `target_line_ids` | One2many → `branch.target.line` | |

Methods:
- `button_reset_target()` — recreates target lines for all months and sale types
- `compute_achievement(month)` — calculates actual sales for the month
- `get_achievement(company, year, month)` — returns dict of `(target, achieved)` tuples per sale type

**`branch.target.line`**

| Field | Type | Description |
|-------|------|-------------|
| `target_id` | Many2one → `branch.target` | |
| `sale_type` | Selection | |
| `month` | Selection | 01–12 |
| `target_value`, `achieved_value` | Float | |

---

#### `employee.target` / `employee.target.line`
**File:** `custom/am_sale_commission/models/employee_target.py`

Similar structure to `branch.target`, scoped per employee.

Methods:
- `button_reset_target()` — recreates target lines
- `compute_achievement(month)` — calculates employee's actual sales by type

---

#### `hr.employee` (inherited)
**File:** `custom/am_sale_commission/models/hr_employee.py`

- `get_targets(date)` — returns targets for requested date

---

#### `hr.job` (inherited) + `hr.referral.range`
**File:** `custom/am_sale_commission/models/hr_job.py`

**`hr.job` additions:**

| Field | Type | Description |
|-------|------|-------------|
| `is_therapist` | Boolean | |
| `is_consultant` | Boolean | |
| `is_body_therapist` | Boolean | |
| `is_senior` | Boolean | Therapist/body therapist only |
| `additional_commission_therapist` | Float | Additional % when branch target met |
| `therapist_referral_range_ids` | One2many → `hr.referral.range` | |

**`hr.referral.range`**

| Field | Type | Description |
|-------|------|-------------|
| `job_id` | Many2one → `hr.job` | Required |
| `sequence` | Integer | |
| `min_amount`, `max_amount` | Float | |
| `commission_percent` | Float | |

---

#### `product.product` (inherited)
**File:** `custom/am_sale_commission/models/product.py`

- `_get_sale_type()` — maps product division and type to sale type (`wellness_product`, `wellness_package`, `fitness_package`, `fitness_product`, `pt_product`, `pt_package`)

---

#### `account.payment` (inherited)
**File:** `custom/am_sale_commission/models/payment.py`

- `commission_line_ids` — Many2many → `staff.commission.line`

---

#### `branch.report` (SQL view)
**File:** `custom/am_sale_commission/models/branch_report.py`

Read-only analytical view of sales data joined with products and companies. `_auto = False`.

Fields: `name`, `date`, `product_id`, `partner_id`, `company_id`, `user_id`, `price_total`, `price_subtotal`, `tendered_amount`, `division`, `detailed_type`, `state`, `discount`, `order_id`

---

### Wizards

| Model | File | Purpose |
|-------|------|---------|
| `wiz.sale.line.commission` | `wizards/wiz_sale_line_commission.py` | Assign therapists/consultants to a sale line |
| `wiz.commission.period` | `wizards/wiz_commission_period.py` | Select month/year for commission calculation |
| `wiz.commission.config` | `wizards/wiz_commission_config.py` | Update commission config (rates, ranges) |
| `wiz.branch.achievement.select.period` | `wizards/wiz_branch_achievement_select_period.py` | Calculate achievement or create commission report |

---

### Controllers

**File:** `custom/am_sale_commission/controllers/commission_report.py`
- Route: `GET /commission_report/download_xlsx`
- Exports commission report to Excel (xlsxwriter), grouped by job title, with calculation detail JSON

---

### Views

| File | Description |
|------|-------------|
| `views/commission_menu.xml` | Main menu under "Performance" (seq 22), "Target" submenu |
| `views/employee_commission.xml` | Forms for `commission.report` and `employee.commission` |
| `views/staff_commission_line.xml` | Tree view of `staff.commission.line` |
| `views/commission_config.xml` | Editable tree of `commission.config` |
| `views/sale.xml` | Inherited sale order — adds consultant/therapist fields, lock/unlock buttons |
| `views/branch_target.xml` | Branch target form with monthly tabs |
| `views/employee_target.xml` | Employee target form |
| `views/calculation_commission.xml` | Wizard actions under "Calculate" submenu |
| `views/hr_job.xml` | Inherited `hr.job` — commission flags, referral ranges |
| `views/branch_report.xml` | Pivot/graph views for branch sales by division |

---

### Automations

| File | Description |
|------|-------------|
| `data/update_commission.xml` | On `account.move` write (posted): calls `compute_commission_amount_paid()` |
| `data/rule_calculation_server_action.xml` | Two server actions for commission calculation (one disabled) |

---

### Security (`security/ir.model.access.csv`)

| Model | Users | Managers |
|-------|-------|----------|
| `branch.target` | Read only | Full |
| `branch.target.line` | Read only | Full |
| `staff.commission.line` | Read/Write | Full |
| `employee.target` | Read only | Full |
| `employee.commission` | — | Full (branch managers only) |
| `commission.report` | — | Full (branch managers only) |
| `commission.config` | Read only | Full |
| Wizard models | — | System admin only |
| `branch.report` | — | Full (branch managers only) |

---

## 2. Payment Module: `am_sale_commission_payment`

**File:** `custom/am_sale_commission_payment/models/sale.py`

**`sale.order.line` addition:**
- `commissionable_amount` (Float) — amount for commission (tendered less vouchers)

**`sale.order` addition:**
- `calculate_line_commissionable_amount()` — updates commissionable amount after payment processing, accounting for vouchers

**File:** `custom/am_sale_commission_payment/models/invoice.py`

**`account.move` override:**
- `action_cancel_payments()` — validates that related commission lines have no other active payments, then deletes related commission lines before canceling payments

---

## 3. Payroll Module: `am_sale_commission_payroll` *(disabled)*

**File:** `custom/am_sale_commission_payroll/payslip.py`

**`hr.payslip` additions:**
- `total_sale()` — total allocated amount for employee in period
- `total_sale_by_type(sale_type)` — total for specific sale type
- `total_branch_sale_type(sale_type)` — branch total for sale type
