# Static Prototype Monitor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Apply the supplied static front-desk monitor design to the secured Odoo monitor.

**Architecture:** Retain the current server projection and JavaScript action handlers. Change only the dashboard template, the rendering markup, and scoped CSS so the prototype's component hierarchy is represented by real monitor records.

**Tech Stack:** Odoo 16 QWeb templates, legacy JavaScript `AbstractAction`, jQuery, SCSS/CSS, Python contract tests.

## Global Constraints

- Do not add frontend dependencies. Embed the prototype SVG sprite geometry in the QWeb asset so the rendered icons match the approved prototype.
- Do not add unprotected `sudo()` reads, polling for Allow Gym approval, or new data fields.
- Preserve secure member, invoice, acknowledgement, and Allow Gym actions.

---

### Task 1: Lock the prototype visual contracts

**Files:**
- Modify: `custom/am_fitness_monitor/tests/test_monitor_frontend_contract.py`
- Modify: `custom/am_fitness_monitor/static/src/xml/monitor_templates.xml`

**Interfaces:**
- Consumes: `FitnessMonitorDashboard` template anchors used by `monitor_mode.js`.
- Produces: stable dashboard regions for rendering and tests.

- [ ] **Step 1: Write visual structure assertions**

```python
self.assertIn('o_monitor_dashboard_layout', template)
self.assertIn('o_monitor_primary_area', template)
self.assertIn('o_monitor_footer', template)
self.assertIn('View all check-ins', template)
```

- [ ] **Step 2: Render the prototype-aligned template regions**

Keep `.o_kiosk_monitor_latest`, `.o_monitor_current_alerts`, `.o_monitor_front_desk_actions`, `.o_monitor_branch_summary`, `.o_kiosk_monitor_alerts`, and `.o_kiosk_monitor_recent` as the JavaScript anchors.

- [ ] **Step 3: Run the focused frontend contract test**

Run: `docker compose -f /Users/jordan/Alitec/docker/odoo16/docker/amore/docker-compose.yml run --rm web odoo -c /etc/odoo/odoo.conf --db_host=db --db_user=odoo --db_password=odoo -d amore_kiosk_test --stop-after-init -u am_fitness_monitor --test-enable --test-tags /am_fitness_monitor:TestMonitorFrontendContract`

Expected: `0 failed, 0 error(s)`.

### Task 2: Render real monitor records in prototype components

**Files:**
- Modify: `custom/am_fitness_monitor/static/src/js/monitor_mode.js`
- Test: `custom/am_fitness_monitor/static/tests/monitor_mode_tests.js`

**Interfaces:**
- Consumes: existing secured `monitor_get_queue`, `monitor_get_detail`, alert and action contracts.
- Produces: compact current alert rows, capability-gated Allow Gym area, global alert rows, and four queue cards.

- [ ] **Step 1: Keep only safe display values in the latest member panel**

Render the name, check-in type, branch, scan time, and next activity when supplied. Do not synthesize unavailable prototype sample values.

- [ ] **Step 2: Keep action controls server-authoritative**

```javascript
if (view.showAllowGym) {
    // enabled versioned action
} else if (view.isR1) {
    // disabled explanatory control only
}
```

- [ ] **Step 3: Render global alerts as compact actionable rows**

Each row must retain `data-alert-id`, member navigation, acknowledgement, and O1 invoice detail controls.

- [ ] **Step 4: Run JavaScript syntax and frontend contracts**

Run: `node --check custom/am_fitness_monitor/static/src/js/monitor_mode.js` and the Task 1 Odoo command.

Expected: no syntax output and `0 failed, 0 error(s)`.

### Task 3: Match prototype spacing and responsive tracks

**Files:**
- Modify: `custom/am_fitness_monitor/static/src/css/monitor_style.css`
- Test: `custom/am_fitness_monitor/tests/test_monitor_frontend_contract.py`

**Interfaces:**
- Consumes: classes created by Tasks 1 and 2.
- Produces: a 2+1 desktop composition, mobile stack, compact queue, and dedicated monitor surface.

- [ ] **Step 1: Scope dashboard-only chrome removal**

```css
body:has(.o_kiosk_monitor_dashboard) > header.o_navbar,
body:has(.o_kiosk_monitor_dashboard) > .test-ribbon { display: none !important; }
```

- [ ] **Step 2: Implement independent primary/sidebar layout tracks**

Use `.o_monitor_dashboard_layout` for primary + sidebar columns and place `.o_kiosk_monitor_recent_section` in `.o_monitor_primary_area`, so the queue is not delayed by the alert sidebar height.

- [ ] **Step 3: Implement queue ribbons and compact alert rows**

Set the desktop queue to four equal cards; give warning, success, and failed queue records visual ribbons. Keep alert rows bounded with `max-height` and `overflow: auto`.

- [ ] **Step 4: Run upgrade and live visual verification**

Run: `docker exec amore-web-1 odoo -c /etc/odoo/odoo.conf --db_host=db --db_user=odoo --db_password=odoo -d 020726-amore-digital-ocean -u am_fitness_monitor --stop-after-init`

Expected: module upgrade exits successfully. Reload the monitor at 1536×1024 and confirm hidden chrome, three main desktop regions, four queue cards, and no console errors.

### Task 4: Final regression verification

**Files:**
- Verify: `custom/am_fitness_monitor/static/src/js/monitor_mode.js`
- Verify: `custom/am_fitness_monitor/static/src/xml/monitor_templates.xml`
- Verify: `custom/am_fitness_monitor/static/src/css/monitor_style.css`

- [ ] **Step 1: Run focused monitor tests**

Run: `docker compose -f /Users/jordan/Alitec/docker/odoo16/docker/amore/docker-compose.yml run --rm web odoo -c /etc/odoo/odoo.conf --db_host=db --db_user=odoo --db_password=odoo -d amore_kiosk_test --stop-after-init -u am_fitness_monitor --test-enable --test-tags /am_fitness_monitor:TestMonitorFrontendContract,/am_fitness_monitor:TestMonitorReadModel`

Expected: `0 failed, 0 error(s)`.

- [ ] **Step 2: Run static checks**

Run: `node --check custom/am_fitness_monitor/static/src/js/monitor_mode.js && git diff --check`

Expected: exit status 0.

### Task 5: Fit the complete monitor inside iPad Air landscape

**Files:**
- Modify: `custom/am_fitness_monitor/static/src/css/monitor_style.css`
- Modify: `custom/am_fitness_monitor/tests/test_monitor_frontend_contract.py`

**Interfaces:**
- Consumes: the existing 1536px prototype canvas under `.o_kiosk_monitor_dashboard` and `.o_kiosk_monitor_shell`.
- Produces: a height-aware iPad Air landscape media query that proportionally scales and centers the full monitor within 1180×820 without changing desktop geometry or secured JavaScript behavior.

- [ ] **Step 1: Write the failing frontend contract**

Add a contract test that requires an iPad landscape media query, a fixed 1536px stage, proportional scale, centered transform origin, viewport clipping, and a compact single-screen height.

- [ ] **Step 2: Run the focused contract and verify RED**

Run the frontend contract harness and expect failure because the iPad-specific media query is absent.

- [ ] **Step 3: Add the minimal height-aware iPad CSS**

Apply the scaled canvas only for landscape viewports from 1000px through 1200px wide and no more than 900px high. Preserve the existing desktop rules outside that range and the existing stacked mobile fallback below 700px.

- [ ] **Step 4: Run the focused contract and static checks**

Run the frontend contract, `node --check`, XML parsing, and `git diff --check`; expect all checks to pass.

- [ ] **Step 5: Verify the live 1180×820 viewport**

Reload Odoo assets at 1180×820. Confirm `scrollWidth <= innerWidth`, `scrollHeight <= innerHeight`, and the footer, queue, main cards, and header are all visible inside the viewport.

### Task 6: Expand check-in history to six full-width records

**Files:**
- Modify: `custom/am_fitness_monitor/static/src/xml/monitor_templates.xml`
- Modify: `custom/am_fitness_monitor/static/src/js/monitor_mode.js`
- Modify: `custom/am_fitness_monitor/static/src/css/monitor_style.css`
- Modify: `custom/am_fitness_monitor/tests/test_monitor_frontend_contract.py`

**Interfaces:**
- Consumes: `this.checkin_records`, the existing secured and bounded `monitor_get_queue` projection, and the existing `.o_kiosk_monitor_recent_section` renderer target.
- Produces: a full-dashboard-width `Check-In History` section whose renderer displays `records.slice(0, 6)` in one row, with no eligibility hint under a disabled Allow Gym action.

- [ ] **Step 1: Write the failing frontend contracts**

Require `Check-In History`, reject `24-hour Check-In Queue`, require `records.slice(0, 6)`, reject the Allow Gym eligibility sentence, and verify the history section appears after the closing primary/sidebar dashboard layout.

- [ ] **Step 2: Run the focused contracts and verify RED**

Run the frontend contract harness. Expect failures for the old heading, four-record slice, hint copy, and partial-width template placement.

- [ ] **Step 3: Apply the minimal template and renderer changes**

Move `.o_kiosk_monitor_recent_section` after `.o_monitor_dashboard_layout`, change the heading to `Check-In History`, delete only `.o_monitor_action_hint` creation, and change `records.slice(0, 4)` to `records.slice(0, 6)`.

- [ ] **Step 4: Expand the history grid without increasing its height**

Set `.o_kiosk_monitor_recent` to `grid-template-columns: repeat(6, minmax(0, 1fr))`. Keep `.o_kiosk_monitor_recent_section` at its existing 206.5px minimum height and preserve the iPad proportional scale.

- [ ] **Step 5: Run regression and live viewport verification**

Run all frontend contracts, the focused Odoo suite, JavaScript syntax, XML parsing, and `git diff --check`. At 1180×820 verify six history cards render on one row, the history section spans the dashboard width, and document overflow remains false on both axes.

### Task 7: Move current alerts into the member card

**Files:**
- Modify: `custom/am_fitness_monitor/static/src/xml/monitor_templates.xml`
- Modify: `custom/am_fitness_monitor/static/src/js/monitor_mode.js`
- Modify: `custom/am_fitness_monitor/static/src/css/monitor_style.css`
- Modify: `custom/am_fitness_monitor/tests/test_monitor_frontend_contract.py`

**Interfaces:**
- Consumes: `latest_checkin.alerts`, `can_view_financial_details`, the existing safe O1 alert details, and `_appendActionArea`.
- Produces: `_renderFrontDeskActions()` for the action-only middle panel and an `.o_monitor_latest_alerts` section inside the latest `.o_monitor_member_card` that renders every unresolved alert once.

- [ ] **Step 1: Write failing ownership and ordering contracts**

Require the middle panel template to contain only `.o_monitor_front_desk_actions`; require `_renderFrontDeskActions()` to render the action heading first; require `.o_monitor_latest_alerts` to append directly to the latest card; reject `unresolved.slice(0, 3)` and the old separate current-alert mount.

- [ ] **Step 2: Run the focused contracts and verify RED**

Run the frontend contract harness. Expect failures because alert ownership and action ordering still belong to the old middle-panel renderer.

- [ ] **Step 3: Make the middle panel action-only**

Remove `.o_monitor_current_alerts` and its divider from QWeb. Replace `_renderCurrentCheckinAlerts()` with `_renderFrontDeskActions()`, append the `Front Desk Actions` heading before the action area, and update `_renderCheckins()` to call the renamed renderer.

- [ ] **Step 4: Render all unresolved alerts inside the latest card**

Filter unacknowledged alerts once in `_renderLatestCheckin()`. Append a full-width `.o_monitor_latest_alerts` section to `$card`, render every alert without slicing, and use the secured invoice button for an authorized O1 alert instead of rendering that alert twice.

- [ ] **Step 5: Bound the embedded alert list**

Make `.o_monitor_latest_alerts` span both card columns. Use a compact two-column `.o_monitor_latest_alert_list` with a bounded maximum height and internal scrolling so unusually long alert sets do not increase the 815.5px member card.

- [ ] **Step 6: Run regression and live viewport verification**

Run all frontend contracts, focused Odoo tests, JavaScript syntax, XML parsing, and `git diff --check`. At 1180×820 verify the action heading is at the top, every current alert is inside the member card, the middle panel has no alert region, and document overflow remains false.
