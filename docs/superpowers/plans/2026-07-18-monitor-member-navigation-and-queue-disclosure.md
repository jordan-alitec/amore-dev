# Monitor Member Navigation and Queue Disclosure Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Open membership forms from every monitor card and collapse the recent check-in queue to one visible record until staff expand it.

**Architecture:** Add client-only card-navigation and queue-disclosure state to the existing monitor action. Reuse Odoo's `ir.actions.act_window` partner-form action and preserve all existing secured monitor RPCs and inner-card controls.

**Tech Stack:** Odoo 16 legacy JavaScript, jQuery, CSS, Odoo Python static-contract tests.

## Global Constraints

- No new RPC, backend fields, bus payloads, or security changes.
- Do not let member navigation intercept Allow Gym, Cancel, Acknowledge, or invoice-details actions.
- Reset the queue to one visible record after filter or explicit refresh.

---

### Task 1: Lock in frontend behavior

**Files:**
- Modify: `custom/am_fitness_monitor/tests/test_monitor_frontend_contract.py`

- [ ] Add a failing static test for `res.partner` form navigation, inner-action exclusion, a visible-record limiter, and queue-toggle labels.
- [ ] Run the focused `TestMonitorFrontendContract` Odoo command and verify the new assertion fails.

### Task 2: Implement card navigation and queue disclosure

**Files:**
- Modify: `custom/am_fitness_monitor/static/src/js/monitor_mode.js`
- Modify: `custom/am_fitness_monitor/static/src/css/monitor_style.css`
- Modify: `custom/am_fitness_monitor/tests/test_monitor_frontend_contract.py`

- [ ] Add one reusable member-card binding that opens `res.partner` in form view and ignores click targets inside existing action controls.
- [ ] Bind that helper to latest, alert, and recent check-in cards after their DOM is rendered.
- [ ] Add `showAllCheckins` state, render only the latest recent record by default, and provide exact expand/collapse button labels.
- [ ] Reset the state on filter and explicit refresh; retain it for ordinary live data updates.
- [ ] Add CSS cursor/focus treatment and queue-toggle spacing.
- [ ] Run focused Odoo tests, JavaScript syntax checking, Python compilation, and `git diff --check`.
- [ ] Commit the JavaScript, CSS, tests, and plan with a Lore-compliant message.
