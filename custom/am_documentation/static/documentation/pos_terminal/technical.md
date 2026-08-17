# am_pos_terminal — Technical Documentation

## Change Log

- **2026-04-22**: Added per-user terminal allow-list support via `res.users.allowed_pos_terminal_ids`, enforced in terminal check-in/sync/session switcher payload and terminal-required create flows.

## Module Info

| Key | Value |
|---|---|
| **Technical Name** | `am_pos_terminal` |
| **Version** | 16.0.1.0.0 |
| **Author** | ALITEC PTE. LTD. |
| **License** | LGPL-3 |
| **Category** | Alitec |

**Dependencies:**

| Module | Purpose |
|---|---|
| `web` | Backend assets, systray, session |
| `am_master` | Configuration menu parent |
| `sale_management` | `sale.order` extension |
| `account` | `account.move`, `account.payment` extensions |
| `am_sale_ui` | POS sale form view inheritance (`terminal_id` on `view_sale_order_pos_form`) |

**Related (optional integration):**

| Module | Purpose |
|---|---|
| `am_mobile_api` | Settings field **Mobile API Default Terminal** and controller context for API-created sales/payments |

---

## Purpose

`am_pos_terminal` introduces a **session-wide POS terminal context**, similar in spirit to the company switcher. Internal users pick a terminal from the backend systray; that choice is stored on `res.users` and exposed through Odoo’s user context as `pos_terminal_id`. Sale orders, customer invoices/credit notes, and payments created in the UI receive a readonly **`terminal_id`** field populated from that context.

---

## Architecture Overview

1. **Master data** — `am.pos.terminal` records define terminals (name, optional company, visibility, color, sequence).
2. **User preference & restriction** — `res.users.context_pos_terminal_id` maps to context key `pos_terminal_id`, and optional `res.users.allowed_pos_terminal_ids` restricts which terminals the user can sign in to.
3. **Session / Web client** — `ir.http.session_info()` enriches the payload with `pos_terminal_switcher` (current id, ordered terminal list for the dropdown, colors).
4. **Sanitization** — On each `session_info` call, `_sync_context_pos_terminal()` clears an invalid selection (wrong company / not visible) and **auto-selects** the first terminal allowed in the current environment when none is set.
5. **Documents** — `sale.order`, `account.move` (out_invoice / out_refund only), and `account.payment` set `terminal_id` on create when context supplies a valid terminal.

---

## Models

### `am.pos.terminal` — `models/pos_terminal.py`

| Field | Type | Notes |
|---|---|---|
| `name` | `Char` | Required, translatable |
| `active` | `Boolean` | Default True |
| `company_id` | `Many2one` → `res.company` | **Optional**. Empty = terminal available in every company; if set, scoped to that company |
| `show_in_odoo` | `Boolean` | Default True. If False, terminal is hidden from the backend switcher (can still be used elsewhere, e.g. API default) |
| `color` | `Char` | Navbar accent color (CSS value), default theme-dependent |
| `sequence` | `Integer` | Display order, default 10 |

**Model order:** `_order = 'sequence, name'`

#### Helpers

| Method | Role |
|---|---|
| `_am_active_company_ids()` | Resolves “active” companies: `cids` cookie ∩ user’s companies, else `allowed_company_ids` / `env.companies` / `env.company` |
| `_am_terminal_domain_current_env()` | Domain for terminals visible in the switcher: active, `show_in_odoo`, and either global (`company_id` empty) or company in active set |
| `_am_require_context_terminal_id()` | Returns `pos_terminal_id` from context; if missing and `from_am_mobile_api` is set, falls back to `ir.config_parameter` `am_mobile_api.mobile_api_terminal_id`; raises **UserError** if missing/invalid, and also enforces `allowed_pos_terminal_ids` when configured |

---

### `res.users` — `models/res_users.py`

| Field | Type | Notes |
|---|---|---|
| `allowed_pos_terminal_ids` | `Many2many` → `am.pos.terminal` | Optional allow-list for check-in. Empty means no extra restriction (all visible terminals allowed) |
| `context_pos_terminal_id` | `Many2one` → `am.pos.terminal` | Domain restricts to active + `show_in_odoo` |

**Constraints:** Selected terminal must be shown in Odoo, belong to a user company when `company_id` is set, belong to the **currently active** company set when applicable, and be part of `allowed_pos_terminal_ids` when that list is configured.

**`_am_allowed_terminal_domain_current_env()`:** Returns switchable terminals for the current request by combining:

- base terminal visibility domain (`active`, `show_in_odoo`, active companies), and
- user allow-list filter (`id in allowed_pos_terminal_ids`) when set.

**`_sync_context_pos_terminal()`:** If current terminal is not in `_am_allowed_terminal_domain_current_env()`, it is cleared; then the **first** terminal from that domain (`order='sequence, name'`) is assigned if any exist.

---

### `ir.http` — `models/ir_http.py`

Extends `session_info()`:

- Calls `_sync_context_pos_terminal()` for internal users before building session data.
- Adds **`pos_terminal_switcher`** to the session dict:
  - `current_id`: from `user_context['pos_terminal_id']`
  - `terminals`: list of `{ id, name, sequence, color, company_id }`, search `order='sequence, name'`, limit 200

Terminal list generation uses `user._am_allowed_terminal_domain_current_env()`, so the systray only receives terminals the user is allowed to check in to.

---

### `sale.order` — `models/sale_order.py`

| Field | Notes |
|---|---|
| `terminal_id` | `Many2one` → `am.pos.terminal`, readonly, not copied |

**`create`:** If `terminal_id` not in vals, sets it from `am.pos.terminal._am_require_context_terminal_id()`.

**`_prepare_invoice`:** Passes `terminal_id` to the invoice vals when present.

---

### `account.move` — `models/account_move.py`

| Field | Notes |
|---|---|
| `terminal_id` | Readonly, not copied |

**`create`:** For `out_invoice` / `out_refund` only, fills `terminal_id` from `_am_require_context_terminal_id()` unless already set or `skip_am_pos_terminal_check` is in context.

---

### `account.payment` — `models/account_payment.py`

| Field | Notes |
|---|---|
| `terminal_id` | Readonly, not copied |

**`create`:** Sets `terminal_id` from context when missing.

---

## Mobile API (`am_mobile_api`)

Not part of `am_pos_terminal`, but dependent on it:

- **Settings:** `res.config.settings.mobile_api_terminal_id` → `ir.config_parameter` `am_mobile_api.mobile_api_terminal_id`. Domain: **global terminals only** (`company_id` unset).
- **Controllers:** API flows use context `from_am_mobile_api=True` and may set `pos_terminal_id` from that parameter so `_am_require_context_terminal_id()` resolves without a browser session.

---

## Security

| Asset | Description |
|---|---|
| `security/ir.model.access.csv` | Users: read `am.pos.terminal`; Settings: full access |
| `security/pos_terminal_rules.xml` | Record rule: user sees terminals with no company **or** company in `company_ids` |

---

## Frontend

| Asset | Role |
|---|---|
| `static/src/js/pos_terminal_systray.js` | Systray dropdown: writes `context_pos_terminal_id`, reloads; filters by active companies; sorts by sequence/name; applies navbar color |
| `static/src/xml/pos_terminal_systray.xml` | OWL template |
| `static/src/scss/pos_terminal_systray.scss` | Toggler styling |

Registry: `systray` item `am_pos_terminal.Switcher`.

---

## Views

| File | Role |
|---|---|
| `views/am_pos_terminal_views.xml` | Tree/form + menu under `am_master.menu_config_general` (**POS Terminals**), `groups="base.group_system"` |
| `views/res_users_views.xml` | User form inheritance: adds `allowed_pos_terminal_ids` for admin configuration |
| `views/sale_order_views.xml` | Standard sale form: `terminal_id` |
| `views/am_sale_ui_sale_order_views.xml` | POS sale form (`am_sale_ui.view_sale_order_pos_form`): `terminal_id` |
| `views/account_move_views.xml` | Invoice form: `terminal_id` (customer inv/refund) |
| `views/account_payment_views.xml` | Payment form: `terminal_id` |

---

## Testing

Tests live under `am_pos_terminal/tests/` (e.g. sync behavior, domain, `context_get` exposure of `pos_terminal_id`, and allowed-terminal enforcement).

---

## Operational Notes

- Users must have a valid terminal in context before creating sales documents from the UI, or they see the configured **UserError** message.
- If `allowed_pos_terminal_ids` is configured for a user, check-in and terminal-dependent create flows are restricted to that allow-list.
- Changing terminal **sequence** in configuration affects dropdown order after reload (session lists are built in `session_info`).
- To bypass terminal injection on specific `account.move` creates, use context `skip_am_pos_terminal_check` (use sparingly).
