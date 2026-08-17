# Monitor Dashboard Visual Design Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Apply the approved three-column front-desk dashboard design while preserving existing monitor data, staff actions, and authorization rules.

**Architecture:** The QWeb template provides the stable header, summary, and layout anchors; legacy monitor JavaScript populates data-dependent cards and summary counts. CSS replaces the current monitor-specific presentation with the screenshot’s card hierarchy, spacing, and responsive fallback.

**Tech Stack:** Odoo 16 QWeb, legacy JavaScript, CSS, QUnit, Odoo contract tests.

## Global Constraints

- Keep monitor RPCs and staff actions unchanged.
- Use only authoritative fields; hide screenshot-only values that cannot be sourced safely.
- Retain new-tab member and protected overdue-invoice navigation.
- Preserve existing dirty user edits outside this implementation slice.

---

### Task 1: Lock the Visual Contract

**Files:**
- Modify: `custom/am_fitness_monitor/tests/test_monitor_frontend_contract.py`
- Modify: `custom/am_fitness_monitor/static/tests/monitor_mode_tests.js`

**Interfaces:**
- Consumes: `FitnessMonitorDashboard._renderCheckins()` and QWeb `FitnessMonitorDashboard`.
- Produces: tests requiring header time/date anchors, branch summary, current-alert panel, and four queue cards.

- [ ] **Step 1: Write failing assertions.**

```python
self.assertIn("o_monitor_branch_summary", template)
self.assertIn("o_monitor_current_alerts", template)
self.assertIn("o_monitor_live_time", template)
self.assertIn("_renderBranchSummary", source)
self.assertIn("RECENT_CHECKIN_LIMIT = 4", source)
```

- [ ] **Step 2: Run `TestMonitorFrontendContract`; expect the missing anchors to fail.**
- [ ] **Step 3: Add a QUnit test that passes five records to `_renderRecentCheckins` and asserts four rendered cards plus a disclosure control.**
- [ ] **Step 4: Commit the RED tests.**

### Task 2: Add the Screenshot Layout Anchors and Data Projections

**Files:**
- Modify: `custom/am_fitness_monitor/static/src/xml/monitor_templates.xml`
- Modify: `custom/am_fitness_monitor/static/src/js/monitor_mode.js`

**Interfaces:**
- Consumes: `checkin_records`, `latest_checkin`, `alertRecordsById`, and `buildPresentation(record, now)`.
- Produces: `_renderBranchSummary()` and `_renderCurrentCheckinAlerts()`.

- [ ] **Step 1: Replace the dashboard body with header, three-column content grid, lower queue section, and footer anchors.**
- [ ] **Step 2: Add summary aggregation.**

```javascript
_renderBranchSummary: function () {
    var records = this.checkin_records || [];
    var counts = {total: records.length, success: 0, warning: 0, blocked: 0};
    _.each(records, function (record) {
        var view = buildPresentation(record, Date.now());
        counts[view.status] += 1;
        if (record.state === 'blocked') { counts.blocked += 1; }
    });
    // Render total, success, warning, and blocked counts into template anchors.
},
```

- [ ] **Step 3: Render the latest check-in’s unresolved alert titles in the current-alert panel and retain `_appendActionArea` for actions.**
- [ ] **Step 4: Run focused contract/QUnit tests; expect PASS.**

### Task 3: Apply the Card Visual System and Responsive Layout

**Files:**
- Modify: `custom/am_fitness_monitor/static/src/css/monitor_style.css`

**Interfaces:**
- Consumes: `o_monitor_*` anchors from Task 2.
- Produces: desktop three-column grid and stacked small-screen layout.

- [ ] **Step 1: Add white rounded panel, heading, semantic status, queue-ribbon, and alert-row rules matching the supplied screenshot.**
- [ ] **Step 2: Add a breakpoint that stacks columns and queue cards below 1100px.**
- [ ] **Step 3: Run `node --check custom/am_fitness_monitor/static/src/js/monitor_mode.js` and `git diff --check`; expect clean output.**

### Task 4: Upgrade and Verify

**Files:**
- Modify: none

- [ ] **Step 1: Upgrade `am_fitness_monitor` on `amore_kiosk_test`; run focused monitor tests.**
- [ ] **Step 2: Upgrade the local `020726-amore-digital-ocean` database and restart the web service.**
- [ ] **Step 3: Hard-refresh the localhost monitor and visually compare header, three columns, alert panels, and queue cards against the supplied design.**
