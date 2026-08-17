# Monitor History, Alerts, and Member Navigation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Limit the inline monitor queue to four cards, disclose the complete filtered history in a popup, simplify alerts, and open members and overdue invoices in new tabs.

**Architecture:** Keep authoritative data in the existing queue and invoice-detail RPC. The legacy JavaScript monitor renders a four-item summary and creates navigation only from server-authorized records.

**Tech Stack:** Odoo 16 legacy JavaScript (`AbstractAction`, jQuery, `web.Dialog`), QUnit, Odoo Python contract tests.

## Global Constraints

- Preserve branch-scoped monitor RPCs and financial-detail capability checks.
- Do not expose alert `safe_details` values in cards.
- Do not change kiosk, attendance, package usage, or entry-log effects.
- Action controls must not trigger member navigation.
- Retain existing dirty user edits; stage only implementation-owned files.

---

### Task 1: Establish Regression Tests

**Files:**
- Modify: `custom/am_fitness_monitor/tests/test_monitor_frontend_contract.py`
- Modify: `custom/am_fitness_monitor/static/tests/monitor_mode_tests.js`

**Interfaces:**
- Consumes: `_renderRecentCheckins`, `_renderAlerts`, `_onOpenMemberForm`, `_onViewInvoiceDetails`.
- Produces: contract and QUnit coverage for four-item summary, complete-history dialog, concise alerts, and new-tab navigation.

- [ ] **Step 1: Add failing contract assertions.**

```python
source = self._monitor_source()
self.assertIn("RECENT_CHECKIN_LIMIT = 4", source)
self.assertIn("_openCheckinHistory", source)
self.assertIn("See all ", source)
self.assertIn("window.open", source)
self.assertNotIn("safeDetails = alert.safe_details", source)
```

- [ ] **Step 2: Add failing QUnit coverage.**

```javascript
QUnit.test("recent queue shows four cards then discloses all records", function (assert) {
    // Render five records; assert four cards plus See all.
    // Invoke disclosure; assert dialog content has five cards.
});
QUnit.test("member card opens form in a new tab", function (assert) {
    // Stub window.open, invoke _onOpenMemberForm, assert a res.partner URL and _blank.
});
```

- [ ] **Step 3: Run tests to verify RED.**

```bash
docker compose -f /Users/jordan/Alitec/docker/odoo16/docker/amore/docker-compose.yml run --rm web odoo -c /etc/odoo/odoo.conf --db_host=db --db_user=odoo --db_password=odoo -d amore_kiosk_test --stop-after-init -u am_fitness_monitor --test-enable --test-tags /am_fitness_monitor:TestMonitorFrontendContract
```

Expected: FAIL because the current code uses `records.slice(0, 1)`, exposes safe details, and uses `do_action` with `target: 'current'`.

- [ ] **Step 4: Commit the RED tests.**

```bash
git add custom/am_fitness_monitor/tests/test_monitor_frontend_contract.py custom/am_fitness_monitor/static/tests/monitor_mode_tests.js
git commit -m "Specify monitor history and navigation behavior"
```

### Task 2: Implement the Four-Card Summary and Full-History Dialog

**Files:**
- Modify: `custom/am_fitness_monitor/static/src/js/monitor_mode.js`
- Modify: `custom/am_fitness_monitor/static/src/css/monitor_style.css`
- Test: `custom/am_fitness_monitor/static/tests/monitor_mode_tests.js`

**Interfaces:**
- Consumes: sorted `this.checkin_records`, `Dialog`, existing member/action card helpers.
- Produces: `RECENT_CHECKIN_LIMIT`, `_renderCheckinCards(records, $container)`, `_openCheckinHistory()`.

- [ ] **Step 1: Extract reusable card rendering and cap summary at four.**

```javascript
var RECENT_CHECKIN_LIMIT = 4;
_renderRecentCheckins: function (records) {
    var $container = this.$('.o_kiosk_monitor_recent').empty();
    this._renderCheckinCards(records.slice(0, RECENT_CHECKIN_LIMIT), $container);
    if (records.length > RECENT_CHECKIN_LIMIT) {
        $('<button class="btn btn-outline-secondary o_monitor_checkin_queue_toggle">')
            .text('See all ' + records.length + ' check-ins').appendTo($container);
    }
},
_openCheckinHistory: function () {
    var $content = $('<div class="o_monitor_checkin_history"/>');
    this._renderCheckinCards(this.checkin_records || [], $content);
    new Dialog(this, {title: _t('Check-in history'), $content: $content,
        buttons: [{text: _t('Close'), close: true}]}).open();
},
```

Replace `showAllCheckins` and inline expansion with `_openCheckinHistory`.

- [ ] **Step 2: Add bounded popup styling.**

```css
.o_monitor_checkin_history {
    max-height: 65vh;
    min-width: min(760px, 80vw);
    overflow-y: auto;
}
```

- [ ] **Step 3: Run the focused QUnit suite to verify GREEN.**

Expected: PASS; four cards remain inline and all matching records render in the dialog.

- [ ] **Step 4: Commit the disclosure behavior.**

```bash
git add custom/am_fitness_monitor/static/src/js/monitor_mode.js custom/am_fitness_monitor/static/src/css/monitor_style.css custom/am_fitness_monitor/static/tests/monitor_mode_tests.js
git commit -m "Keep monitor queue compact with full-history popup"
```

### Task 3: Simplify Alerts and Use Safe New-Tab Navigation

**Files:**
- Modify: `custom/am_fitness_monitor/static/src/js/monitor_mode.js`
- Modify: `custom/am_fitness_monitor/tests/test_monitor_frontend_contract.py`
- Modify: `custom/am_fitness_monitor/static/tests/monitor_mode_tests.js`

**Interfaces:**
- Consumes: `record.member_id`, `record.can_view_financial_details`, `monitor_get_unpaid_invoice_details()`.
- Produces: concise alert cards, member form tabs, capability-gated overdue-invoice tabs.

- [ ] **Step 1: Remove safe-detail rendering.**

```javascript
$('<p>').text(alert.staff_message || 'Please review this member.').appendTo($alert);
// Do not create o_monitor_alert_card_details or iterate alert.safe_details.
```

- [ ] **Step 2: Add new-tab member navigation.**

```javascript
_openMemberTab: function (memberId) {
    var cids = (session.user_context.allowed_company_ids || []).join(',');
    window.open('/web#id=' + memberId + '&model=res.partner&view_type=form&cids=' + cids, '_blank', 'noopener');
},
```

Call this helper only after `_onOpenMemberForm`'s action-area propagation guard.

- [ ] **Step 3: Make O1 open authorized overdue invoices in a tab.**

Call `monitor_get_unpaid_invoice_details` first. After its capability re-check, use only returned authorized invoice IDs to open the account-move list in `window.open(..., '_blank', 'noopener')`. If an Odoo list action cannot safely carry the ID domain in a URL, add a branch-authorized server method returning an exact list action URL; do not place financial details in the URL.

- [ ] **Step 4: Run QUnit and contract tests to verify GREEN.**

Expected: PASS.

- [ ] **Step 5: Commit the alert and navigation behavior.**

```bash
git add custom/am_fitness_monitor/static/src/js/monitor_mode.js custom/am_fitness_monitor/static/tests/monitor_mode_tests.js custom/am_fitness_monitor/tests/test_monitor_frontend_contract.py
git commit -m "Open monitor records without cluttering alerts"
```

### Task 4: Verify the User Flows

**Files:**
- Modify: none

**Interfaces:**
- Consumes: upgraded monitor assets and Bugis demo records.
- Produces: evidence for the requested interactions.

- [ ] **Step 1:** Upgrade `am_fitness_monitor` and hard refresh the monitor.
- [ ] **Step 2:** With more than four queue rows, verify four inline cards and full filtered history in the popup.
- [ ] **Step 3:** Verify concise alert cards; confirm O1 opens authorized overdue invoices in a separate tab.
- [ ] **Step 4:** Verify card whitespace opens member forms in a separate tab while buttons do not navigate.
- [ ] **Step 5:** Run `git diff --check` and use a Lore-compliant commit for only implementation-owned files.
