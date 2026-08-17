# Monitor Alert Card Parity Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make Member Alerts a fixed-height, scrolling panel whose cards use the Recent Check-Ins presentation and retain acknowledgement actions.

**Architecture:** Leave the secured `alert_items` contract and acknowledgement RPC unchanged. Replace only the alert DOM composition and CSS, reusing the existing recent-card classes.

**Tech Stack:** Odoo 16 legacy JavaScript, jQuery, CSS, Odoo static-contract tests.

## Global Constraints

- Change only `am_fitness_monitor` presentation.
- Keep alert grouping, authorization, and acknowledgement semantics unchanged.
- Use the latest check-in desktop height (430px) and internal scrolling.

---

### Task 1: Lock in the presentation contract

**Files:**
- Modify: `custom/am_fitness_monitor/tests/test_monitor_frontend_contract.py`

- [ ] **Step 1: Add a failing static test**

Assert that `_renderAlerts()` creates an `o_kiosk_monitor_recent_item o_monitor_alert_checkin_card`, retains `.o_monitor_acknowledge_alert`, and that the stylesheet contains the bounded scrolling alert-list selectors.

- [ ] **Step 2: Run the focused monitor test and observe the assertion failure**

```bash
docker compose -f /Users/jordan/Alitec/docker/odoo16/docker/amore/docker-compose.yml run --rm web odoo -c /etc/odoo/odoo.conf --stop-after-init -d amore_kiosk_test -u am_fitness_monitor --test-enable --test-tags /am_fitness_monitor:TestMonitorFrontendContract --log-level=test
```

### Task 2: Apply compact-card parity

**Files:**
- Modify: `custom/am_fitness_monitor/static/src/js/monitor_mode.js:1040-1116`
- Modify: `custom/am_fitness_monitor/static/src/css/monitor_style.css:631-721`
- Modify: `custom/am_fitness_monitor/tests/test_monitor_frontend_contract.py`

- [ ] **Step 1: Render each unresolved check-in as a recent-check-in card**

Add the member avatar and `o_monitor_recent_body` structure, preserving the current member name, check-in time, activity, alert details, invoice-details control, and `.o_monitor_acknowledge_alert` button data attributes.

- [ ] **Step 2: Make Member Alerts match the latest-card height**

Set the side panel to a 430px bounded height and make `.o_monitor_alert_cards` scroll internally. Remove rules made obsolete by the old header-only alert card.

- [ ] **Step 3: Run the focused test and static checks**

```bash
node --check custom/am_fitness_monitor/static/src/js/monitor_mode.js
python3 -m py_compile custom/am_fitness_monitor/tests/test_monitor_frontend_contract.py
git diff --check
```

- [ ] **Step 4: Commit the completed change**

Commit the JavaScript, CSS, test, and plan with a Lore-compliant commit message.
