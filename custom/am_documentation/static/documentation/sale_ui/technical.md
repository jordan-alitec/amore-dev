# am_sale_ui — Technical Documentation

## Module Info

| Key | Value |
|---|---|
| **Technical Name** | `am_sale_ui` |
| **Version** | 16.0.0.0.0.0 |
| **Author** | ALITEC PTE. LTD. |
| **License** | LGPL-3 |
| **Category** | Alitec |

**Dependencies:**

| Module | Purpose |
|---|---|
| `am_sale_cancel` | Cancellation logic and downstream cancel workflows |
| `account` | Invoicing and monetary field currency resolution |
| `am_loyalty` | Loyalty points fields on `sale.order` |
| `am_operation_session` | Session/shift management and session closing action |
| `am_sale_discount` | Discount computation, lock fields, and discount actions |
| `am_sale_referral` | Referral gift eligibility and redemption |
| `am_locker` | Locker branch assignment and expiry fields |

---

## Architecture Overview

`am_sale_ui` is a **pure UI layer**. It adds no standalone business logic — all core workflows (discount calculation, payment processing, package conversion, commission computation) are implemented in the dependency modules. This module's responsibilities are:

1. Adding the `pos_panel_section` navigation state to `sale.order`
2. Adding the `pos_display` computed field to `sale.order.line` for POS-formatted display
3. Providing the complete form and tree views for POS-style order management
4. Registering the custom OWL `PosPanelWidget` field widget
5. Adjusting company-level record rules for cross-branch order visibility

---

## Models

### `sale.order` — `models/sale_order.py`

Inherits `sale.order`. Adds one field and four action methods.

#### Field

| Field | Type | Default | Description |
|---|---|---|---|
| `pos_panel_section` | `Selection` | `'products'` | Controls which left-panel section is active in the form view |

**Selection values:** `products`, `payment`, `locker`, `conversion`

This field is a **UI state field only** — it is stored but has no downstream business effect beyond controlling view rendering.

#### Methods

```python
def action_pos_view_products(self)    # sets pos_panel_section = 'products'
def action_pos_view_payment(self)     # sets pos_panel_section = 'payment'
def action_pos_view_locker(self)      # sets pos_panel_section = 'locker'
def action_pos_view_conversion(self)  # sets pos_panel_section = 'conversion'
```

Each method sets the field value. The `PosPanelWidget` JS component writes directly via `props.update(value)` — it does **not** call these Python methods; the field write triggers the update.

---

### `sale.order.line` — `models/sale_order_line.py`

Inherits `sale.order.line`. Adds one computed field.

#### Field

| Field | Type | Store | Description |
|---|---|---|---|
| `pos_display` | `Text` | No | Formatted string for display in the POS order lines tree |

#### Compute: `_compute_pos_display()`

**Dependencies:** `product_id.default_code`, `product_id.name`, `product_uom_qty`, `price_unit`, `display_type`, `name`

**Logic:**
- If `display_type == 'line_section'`: output is the raw `name` (section header row)
- Otherwise: outputs a two-line string:
  - Line 1: `"{qty} x ({code}) - {name}"` — omits the code parentheses if no `default_code`
  - Line 2: `"     Unit Price: {symbol} {price:,.2f}"`

---

## Views — `views/sale_order_views.xml`

### Tree View (`view_sale_order_pos_tree`)

Replaces the standard sale order list for POS navigation. Columns:

| Column | Widget / Decoration |
|---|---|
| `name` | Order number |
| `date_order` | `date` widget |
| `partner_id` | Member |
| `membership` | Membership |
| `company_id` | Hidden unless multi-company; optional |
| `amount_total` | `monetary`, sum, `fw-bold` |
| `state` | `badge` — success: sale/done; info: draft/sent |
| `invoice_status` | `badge` — success: invoiced; info: to invoice; warning: upselling |

---

### Form View (`view_sale_order_pos_form`)

Three-column layout using inline flex widths (not Bootstrap `col-X` classes):

| Column | Width | Content |
|---|---|---|
| Left | 15% | Section navigation + ADD buttons + Filters |
| Centre | 55% | Member info + section-specific content (packages, conversion, payment, locker) |
| Right | 30% | Order lines notebook (Items + Commission tabs) |

Columns are separated by `border-right: 1px solid #e6e6e6`. The left and centre columns use `pe-3`/`px-3` padding. A thick horizontal rule (`border-top: 3px solid #c0c0c0`) separates the section navigation buttons from the ADD / Filter content below.

#### Header Buttons

| Button | States / Conditions | Notes |
|---|---|---|
| **Confirm and Pay** | draft, sent | Primary action |
| **Redeem Referral Gift** | draft + eligible partner | Hidden otherwise |
| **Item Discount** | draft + not item_discount_lock | |
| **Category Discount** | draft + not category_discount_lock | |
| **Order Discount** | draft + not order_discount_lock | |
| **Cancel** | All except cancelled | |
| **Reset to Draft** | cancel | |
| **Commission Lock** | commission_locked = False | Toggles with Unlock |
| **Commission Unlock** | commission_locked = True | Toggles with Lock |

Status bar progression: `draft` → `sent` → `sale`

#### Left Column — Section Navigation + ADD + Filters

**Top area:** `PosPanelWidget` renders section navigation buttons. A thick `<hr>` separates the navigation from the contextual content below.

**Bottom area** (visible only when `pos_panel_section == 'products'`):

- **ADD** header separator
- Buttons: `action_populate_select_product` ("Package"), `action_populate_add_product` ("Product"), `action_admin_fee` ("Admin Fee"), `action_use_loyalty` ("Loyalty"), `button_pay_deposit` ("Pay Deposit" — hidden when order already has lines)
- **Filters** group: `division`, `am_type` (labelled "Type"), `pos_categ_id` (labelled "Category"), `name_search` (labelled "Keyword"), followed by inline **Package** and **Product** buttons inside the group

#### Centre Column — Member Info + Sections

**Always visible:**
- `oe_title` with order `name` (read-only)
- **Member Info** group: `partner_id`, `loyalty_point`, `expiring_loyalty_point`, `explain_mode` toggle (visible after sale/locked state)

**Products section** (`pos_panel_section == 'products'`):
- **Packages** separator + `filtered_product_ids` editable tree — shows matching packages; columns: `default_code`, `name`, `price`, `loyalty_point`, `qty`; buttons: Birthday (conditional), Add, Redeem (conditional)
- Branch selection is handled by the `wiz.sale.branch.select` wizard in `am_operation` (see below)

**Conversion section** (`pos_panel_section == 'conversion'`):
- `use_conversion` toggle
- Action buttons (Member Package, Convert, Reverse, Apply) — visible in draft with use_conversion
- `package_simulator_ids` read-only tree
- Conversion amount summary (applied/unapplied service and credit amounts)

**Payment section** (`pos_panel_section == 'payment'`):
- Apply Deposit button, `applied_deposit_ids` tags, `in_house_payment`, `ihp_id`
- Technical fields under `group_no_one`: `stop_add_package`, `discount_unallocated`, discount lock fields

**Locker section** (`pos_panel_section == 'locker'`, only when `locker_branch_id` is set):
- `locker_branch_id`, `old_expiry_date`, `new_expiry_date`, `old_rental_partner_id` — all read-only

#### Right Column — Order Lines

**Items tab** — tree of `line_no_downpayment_ids` with class `o_sale_ui_lines`:

| Column | Notes |
|---|---|
| `pos_display` | Description |
| `product_uom_qty` | Conditionally visible (explain mode) |
| `price_unit` | Conditionally visible (explain mode) |
| `price_subtotal` | Monetary; visible when not in explain mode |
| `tendered_amount` | Monetary; visible in explain mode |
| Explain button | Opens discount detail for the line (explain mode only) |
| +/− buttons | Quantity adjust (conditional) |
| Delete | Remove line (draft + non-section rows) |
| Remove (order) | Remove applied order discount |
| Remove (category) | Remove applied category discount |

**Commission tab** — visible to `base.group_system` only. Shows `order_line` with commission breakdown and an update button per line.

Both tabs show Total and Tax totals at the bottom.

---

## Custom OWL Widget: `PosPanelWidget`

### Files

| File | Purpose |
|---|---|
| `static/src/js/pos_panel_widget.js` | Component definition and registry registration |
| `static/src/xml/pos_panel_widget.xml` | OWL template |

### Registration

```javascript
registry.category("fields").add("pos_panel_widget", PosPanelWidget);
```

Used in views as:
```xml
<field name="pos_panel_section" widget="pos_panel_widget"/>
```

### Component: `PosPanelWidget`

**Props:** standard `standardFieldProps` (includes `record`, `name`, `update`)

**Options array** (rendered as buttons):

```javascript
[
    { value: 'products',   label: 'PACKAGE / PRODUCT', visible: true },
    { value: 'conversion', label: 'CONVERSION',         visible: true },
    { value: 'payment',    label: 'PAYMENT',            visible: true },
    { value: 'locker',     label: 'LOCKER',             visible: hasLocker },
]
```

All sections are always visible (including PACKAGE / PRODUCT after confirm). LOCKER is only shown when `locker_branch_id` is set on the record.

**Auto-switch logic** (`useEffect`):

```javascript
useEffect(() => {
    if (record.data.state !== 'draft' && record.data[name] === 'products') {
        props.update('payment');
    }
}, () => [record.data.state, record.data[name]]);
```

When the order leaves `draft` state with the products section active, the widget automatically switches to `payment`.

**Selection:** clicking a button calls `props.update(value)`, which writes the new value to `pos_panel_section` via the standard Odoo field update mechanism.

### Template (`am_sale_ui.PosPanelWidget`)

Renders a vertical flex column of link-style buttons. Buttons have no border or background (`background: none; border: none`). All labels are **bold** (`fw-bold`). The **active** section is additionally `text-primary` with `text-decoration-underline`. Inactive sections are `text-muted`.

```xml
<button
    t-att-class="'w-100 text-start ' +
        (active ? 'text-decoration-underline text-primary fw-bold'
                : 'text-muted fw-bold')"
    style="background: none; border: none; padding: 4px 2px; cursor: pointer;">
```

---

## Branch Selection Wizard — `am_operation`

Branch selection for `sale.filtered.product` rows has been moved out of the inline tree and into a dedicated wizard: `wiz.sale.branch.select` in `am_operation/wizards/wiz_sale_branch_select.py`.

**Trigger:** when `sale.filtered.product.add_product()` is called and `branch_required = True` with no `usage_branch_ids` set, the method returns a window action opening the wizard in `target: 'new'`.

**Wizard fields:**

| Field | Description |
|---|---|
| `filtered_product_id` | Link to the `sale.filtered.product` row (invisible in form) |
| `usage_branch_ids` | Many2many to `res.company`; filtered by `branch_domain` |
| `branch_domain` | Related from `filtered_product_id.branch_domain` |

**Confirm action (`action_confirm`):** writes `usage_branch_ids` back to the `filtered_product` record and calls `add_product()` again (which now has branches set and proceeds to create the order line).

---

## CSS — `static/src/css/sale_order.css`

```css
.o_sale_ui_lines tr.o_data_row.fw-bold td {
    background-color: #DDDDDD;
}
```

Applied to the order lines tree (class `o_sale_ui_lines`). Section header rows rendered by Odoo with `fw-bold` get a light grey background to visually separate package groups from their product lines.

---

## Security — `security/ir_rule.xml`

```xml
<record id="sale.sale_order_comp_rule" model="ir.rule">
    <field name="perm_read" eval="False"/>
</record>
```

**Effect:** Disables the `perm_read` flag on Odoo's built-in `sale_order_comp_rule` (the rule that restricts reading sale orders to the user's own company). Cross-branch visibility is re-applied by rules in `am_operation`.

> This is a global change affecting all users.

---

## Session Closing Menu — `views/session_closing.xml`

Adds a **Session Closing** menu item under the POS root menu:

```xml
<menuitem id="menu_pos_amore_sale_session"
          name="Session Closing"
          parent="am_sale_ui.menu_point_of_sale_root"
          action="am_operation_session.action_amore_sale_session"
          sequence="20"/>
```

---

## Extending This Module

### Adding a New Panel Section

1. Add a new selection value to `pos_panel_section` in `models/sale_order.py`
2. Add a corresponding `action_pos_view_<name>()` method
3. Add the new option to the `options` getter in `static/src/js/pos_panel_widget.js`
4. Add a new `<div>` block in the form view with `attrs="{'invisible': [('pos_panel_section', '!=', 'your_value')]}"` inside the centre column

### Extending the Order Lines Tree

The order lines tree uses `line_no_downpayment_ids` (a filtered many2many defined in a dependency). To add columns, inherit `view_sale_order_pos_form` and add `<field>` elements to the `o_sale_ui_lines` tree using `xpath`.

### Adding Header Buttons

Inherit `view_sale_order_pos_form` and use `xpath` targeting the `<header>` element. Follow the existing pattern of `attrs`-based visibility using `state` and lock field combinations.
