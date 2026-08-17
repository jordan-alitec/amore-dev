odoo.define("am_fitness_monitor.monitor_mode_tests", function (require) {
    "use strict";

    var monitor = require("am_fitness_monitor.kiosk_monitor");
    var session = require("web.session");

    function deferred() {
        var resolve;
        var reject;
        var promise = new Promise(function (resolvePromise, rejectPromise) {
            resolve = resolvePromise;
            reject = rejectPromise;
        });
        return {promise: promise, resolve: resolve, reject: reject};
    }

    function flushPromises() {
        return Promise.resolve().then(function () {
            return Promise.resolve();
        });
    }

    QUnit.module("Amore fitness monitor state");

    QUnit.test("Allow Gym is visible only for actionable R1", function (assert) {
        var base = {
            state: "blocked",
            result_code: "R1_CLASS_LATE",
            origin_block_code: "R1_CLASS_LATE",
            allow_gym_state: "none",
            can_allow_gym: true,
        };
        assert.ok(monitor.buildPresentation(base, Date.now()).showAllowGym);
        assert.notOk(monitor.buildPresentation(Object.assign({}, base, {can_allow_gym: false}), Date.now()).showAllowGym);
        assert.notOk(monitor.buildPresentation(Object.assign({}, base, {state: "success"}), Date.now()).showAllowGym);
        assert.notOk(monitor.buildPresentation(Object.assign({}, base, {allow_gym_state: "expired"}), Date.now()).showAllowGym);
        assert.notOk(monitor.buildPresentation(Object.assign({}, base, {result_code: "OTHER"}), Date.now()).showAllowGym);
    });

    QUnit.test("package warning is not shown for missing staff permission", function (assert) {
        var base = {
            state: "blocked",
            result_code: "R1_CLASS_LATE",
            origin_block_code: "R1_CLASS_LATE",
            allow_gym_state: "none",
            can_allow_gym: false,
        };

        assert.notOk(monitor.buildPresentation(Object.assign({}, base, {
            allow_gym_unavailable_reason: "not_authorized",
        }), Date.now()).showIneligible);
        assert.ok(monitor.buildPresentation(Object.assign({}, base, {
            allow_gym_unavailable_reason: "no_eligible_package",
        }), Date.now()).showIneligible);
    });

    QUnit.test("grant response presents waiting rescan and never success", function (assert) {
        var view = monitor.buildPresentation({
            state: "waiting_rescan",
            result_code: "R1_CLASS_LATE",
            origin_block_code: "R1_CLASS_LATE",
            allow_gym_state: "granted",
            allow_gym_expires_at: "2026-07-15 12:01:00",
            can_cancel_allow_gym: true,
        }, moment.utc("2026-07-15 12:00:00").valueOf());
        assert.strictEqual(view.statusText, "Waiting for member to rescan");
        assert.notOk(view.isSuccess);
        assert.ok(view.showCancel);
        assert.strictEqual(view.countdownSeconds, 60);
    });

    QUnit.test("consumed final gym success retains original R1 audit badge", function (assert) {
        var view = monitor.buildPresentation({
            state: "success",
            checkin_type: "gym",
            result_code: "GYM_CHECKIN_SUCCESS",
            origin_block_code: "R1_CLASS_LATE",
            allow_gym_state: "consumed",
        }, Date.now());
        assert.strictEqual(view.statusText, "Gym check-in successful");
        assert.ok(view.isSuccess);
        assert.strictEqual(view.auditText, "Originally blocked: late for class");
        assert.notOk(view.showAllowGym);
    });

    QUnit.test("authoritative merge ignores stale sequence and version", function (assert) {
        var current = {checkin_id: 7, sync_sequence: 12, version: 3, state: "success"};
        assert.notOk(monitor.isNewerRecord(current, {checkin_id: 7, sync_sequence: 11, version: 9}));
        assert.notOk(monitor.isNewerRecord(current, {checkin_id: 7, sync_sequence: 12, version: 3}));
        assert.ok(monitor.isNewerRecord(current, {checkin_id: 7, sync_sequence: 12, version: 4}));
        assert.notOk(monitor.isNewerRecord(current, {checkin_id: 7, sync_sequence: 13, version: 1}));
        assert.ok(monitor.isNewerRecord(current, {checkin_id: 7, sync_sequence: 13, version: 4}));
    });

    QUnit.test("bus payload is only a validated newer invalidation", function (assert) {
        var payload = {
            checkin_id: 7,
            checkin_uuid: "opaque",
            branch_id: 2,
            state: "waiting_rescan",
            version: 2,
            sync_sequence: 14,
        };
        assert.ok(monitor.isAcceptedInvalidation(payload, 2, {sync_sequence: 13, version: 1}));
        assert.notOk(monitor.isAcceptedInvalidation(payload, 3, null));
        assert.notOk(monitor.isAcceptedInvalidation(Object.assign({}, payload, {member_name: "PII"}), 2, null));
        assert.notOk(monitor.isAcceptedInvalidation(Object.assign({}, payload, {sync_sequence: 12}), 2, {sync_sequence: 13, version: 1}));
    });

    QUnit.test("cursor is branch and session scoped", function (assert) {
        var values = {};
        var storage = {
            getItem: function (key) { return values[key] || null; },
            setItem: function (key, value) { values[key] = value; },
            removeItem: function (key) { delete values[key]; },
        };
        var cursor = new monitor.CursorStore(storage, "db-a", 9);
        cursor.write(3, 41);
        assert.strictEqual(cursor.read(3), 41);
        assert.strictEqual(cursor.read(4), 0);
        assert.strictEqual(new monitor.CursorStore(storage, "db-a", 10).read(3), 0);
        assert.strictEqual(new monitor.CursorStore(storage, "db-b", 9).read(3), 0);
    });

    QUnit.test("monitor menu lists allowed-company context with the active branch first", function (assert) {
        var branches = monitor.buildMonitorBranches({
            current_company: 98,
            allowed_companies: {
                98: {id: 98, name: "BUGIS JUNCTION", company_registry: "BUGIS"},
                104: {id: 104, name: "HILLION MALL", company_registry: "HILLION"},
                105: {id: 105, name: "HEARTLAND MALL", company_registry: "HEARTLAND"},
            },
        }, [104, 98]);

        assert.deepEqual(branches, [
            {id: 104, name: "HILLION MALL", code: "HILLION", is_current: true},
            {id: 98, name: "BUGIS JUNCTION", code: "BUGIS", is_current: false},
            {id: 105, name: "HEARTLAND MALL", code: "HEARTLAND", is_current: false},
        ]);
    });

    QUnit.test("selecting another allowed branch switches company before opening", function (assert) {
        var originalSetCompanies = session.setCompanies;
        var switched;
        var prepared;
        var opened = false;
        session.setCompanies = function (mainCompanyId, companyIds) {
            switched = {mainCompanyId: mainCompanyId, companyIds: companyIds};
        };
        try {
            monitor.FitnessMonitorMode.prototype._onStartBranchMonitor.call({
                branch_id: 98,
                available_branches: [
                    {id: 98, name: "BUGIS JUNCTION", is_current: true},
                    {id: 104, name: "HILLION MALL", is_current: false},
                    {id: 105, name: "HEARTLAND MALL", is_current: false},
                ],
                active_company_ids: [98],
                _prepareBranchDashboardRoute: function (branch) { prepared = branch.id; },
                _openBranchMonitor: function () { opened = true; },
                displayNotification: function () {},
            }, {
                currentTarget: $("<button data-branch-id='104'>")[0],
            });
            assert.strictEqual(prepared, 104);
            assert.deepEqual(switched, {mainCompanyId: 104, companyIds: [98, 104]});
            assert.notOk(opened, "dashboard waits for the company reload");
        } finally {
            session.setCompanies = originalSetCompanies;
        }
    });

    QUnit.test("branch switch prepares the dashboard route before Odoo reloads", function (assert) {
        var originalPushState = $.bbq.pushState;
        var pushed;
        $.bbq.pushState = function (state, mode) { pushed = {state: state, mode: mode}; };
        try {
            monitor.FitnessMonitorMode.prototype._prepareBranchDashboardRoute.call({}, {
                id: 104,
                name: "HILLION MALL",
            });
            assert.deepEqual(pushed, {
                state: {
                    action: "fitness_monitor_dashboard",
                    branch_id: 104,
                    branch_name: "HILLION MALL",
                    company_name: "HILLION MALL",
                    company_image_url: "/web/image?model=res.company&id=104&field=logo_web",
                    mode: "branch",
                },
                mode: 0,
            });
        } finally {
            $.bbq.pushState = originalPushState;
        }
    });

    QUnit.test("sync pages advance strictly and retain has-more state", function (assert) {
        var first = monitor.validateSyncPage({items: [{checkin_id: 1, branch_id: 2, sync_sequence: 200, version: 1}], next_sequence: 200, has_more: true}, 0, 2);
        var second = monitor.validateSyncPage({items: [{checkin_id: 2, branch_id: 2, sync_sequence: 240, version: 1}], next_sequence: 240, has_more: false}, first.nextSequence, 2);
        assert.strictEqual(first.nextSequence, 200);
        assert.ok(first.hasMore);
        assert.strictEqual(second.nextSequence, 240);
        assert.notOk(second.hasMore);
        assert.throws(function () {
            monitor.validateSyncPage({items: [], next_sequence: 200, has_more: true}, 200, 2);
        }, /did not advance/);
        assert.throws(function () {
            monitor.validateSyncPage({items: [{checkin_id: 1, branch_id: 3, sync_sequence: 201, version: 1}], next_sequence: 201, has_more: false}, 200, 2);
        }, /invalid record/);
    });

    QUnit.test("live policy defines lost-event fallback and stale threshold", function (assert) {
        assert.ok(monitor.LIVE_SYNC_POLICY.connectedMinMs >= 15000);
        assert.ok(monitor.LIVE_SYNC_POLICY.connectedMaxMs <= 30000);
        assert.ok(monitor.LIVE_SYNC_POLICY.disconnectedMinMs >= 3000);
        assert.ok(monitor.LIVE_SYNC_POLICY.disconnectedMaxMs <= 5000);
        assert.ok(monitor.LIVE_SYNC_POLICY.staleAfterMs > monitor.LIVE_SYNC_POLICY.disconnectedMaxMs);
        assert.strictEqual(
            monitor.LIVE_SYNC_POLICY.staleAfterMs,
            monitor.LIVE_SYNC_POLICY.connectedMaxMs * monitor.LIVE_SYNC_POLICY.missedPollsBeforeStale
        );
    });

    QUnit.test("server monitor policy accepts short and long windows plus page bounds", function (assert) {
        assert.deepEqual(
            monitor.normalizeMonitorPolicy({active_hours: 6, page_size: 1}),
            {activeHours: 6, pageSize: 1}
        );
        assert.deepEqual(
            monitor.normalizeMonitorPolicy({active_hours: 48, page_size: 500}),
            {activeHours: 48, pageSize: 500}
        );
        assert.throws(function () {
            monitor.normalizeMonitorPolicy({active_hours: 0, page_size: 200});
        }, /invalid monitor policy/);
        assert.throws(function () {
            monitor.normalizeMonitorPolicy({active_hours: 24, page_size: 501});
        }, /invalid monitor policy/);
    });

    QUnit.test("queue policy is installed before the initial authoritative merge", async function (assert) {
        var prototype = monitor.FitnessMonitorDashboard.prototype;
        var oldRecord = {
            checkin_id: 71,
            branch_id: 2,
            version: 1,
            sync_sequence: 1,
            checkin_time: moment.utc().subtract(30, "hours").format("YYYY-MM-DD HH:mm:ss"),
        };
        var context = {
            branch_id: 2,
            filters: {},
            recordsById: {},
            monitorPolicy: {activeHours: 24, pageSize: 200},
            _rpc: function () {
                return Promise.resolve({
                    items: [oldRecord],
                    policy: {active_hours: 48, page_size: 1},
                });
            },
            _refreshLatest: function () {},
        };
        context._matchesFilters = prototype._matchesFilters;
        context._mergeAuthoritativeRecord = prototype._mergeAuthoritativeRecord;

        await prototype._loadQueue.call(context);

        assert.strictEqual(context.monitorPolicy.activeHours, 48);
        assert.strictEqual(context.monitorPolicy.pageSize, 1);
        assert.strictEqual(context.recordsById[71], oldRecord);
    });

    QUnit.test("configured policy drives sync page size and client cutoff", async function (assert) {
        var prototype = monitor.FitnessMonitorDashboard.prototype;
        var request;
        var context = {
            branch_id: 2,
            cursor: 0,
            cursorStore: {write: function () {}},
            monitorPolicy: {activeHours: 6, pageSize: 1},
            filters: {},
            recordsById: {},
            syncFlight: null,
            syncGeneration: 0,
            destroyed: false,
            busServiceConnected: false,
            errorCount: 0,
            _rpc: function (value) {
                request = value;
                return Promise.resolve({items: [], next_sequence: 0, has_more: false});
            },
            _updateRealtimeIndicator: function () {},
            _updateStaleBanner: function () {},
            _refreshLatest: function () {},
            _renderCheckins: function () {},
            _scheduleSync: function () {},
        };
        context._matchesFilters = prototype._matchesFilters;
        context._mergeAuthoritativeRecord = prototype._mergeAuthoritativeRecord;

        assert.notOk(context._matchesFilters({
            checkin_time: moment.utc().subtract(7, "hours").format("YYYY-MM-DD HH:mm:ss"),
        }));
        context.monitorPolicy.activeHours = 48;
        assert.ok(context._matchesFilters({
            checkin_time: moment.utc().subtract(30, "hours").format("YYYY-MM-DD HH:mm:ss"),
        }));
        await prototype._syncFromCursor.call(context);
        assert.strictEqual(request.args[2], 1);
    });

    QUnit.test("recent empty state reflects configured active window", function (assert) {
        var $fixture = $("<div><div class='o_kiosk_monitor_recent'/></div>");
        var context = {
            monitorPolicy: {activeHours: 6, pageSize: 200},
            $: function (selector) { return $fixture.find(selector); },
        };

        monitor.FitnessMonitorDashboard.prototype._renderRecentCheckins.call(context, []);

        assert.strictEqual(
            $fixture.find(".o_kiosk_monitor_recent_empty").text(),
            "No check-ins in the last 6 hours."
        );
    });

    QUnit.test("refresh prunes a row after the active window elapses", function (assert) {
        var prototype = monitor.FitnessMonitorDashboard.prototype;
        var originalNow = moment.now;
        var now = Date.UTC(2026, 6, 15, 12, 0, 0);
        var context = {
            monitorPolicy: {activeHours: 1, pageSize: 200},
            filters: {},
            recordsById: {
                7: {
                    checkin_id: 7,
                    branch_id: 1,
                    checkin_time: moment.utc(now - 30 * 60 * 1000).format("YYYY-MM-DD HH:mm:ss"),
                    sync_sequence: 7,
                },
            },
        };
        context._matchesFilters = function (record) {
            return prototype._matchesFilters.call(context, record);
        };
        moment.now = function () { return now; };
        try {
            prototype._refreshLatest.call(context);
            assert.strictEqual(context.checkin_records.length, 1);
            now += 2 * 60 * 60 * 1000;
            prototype._refreshLatest.call(context);
            assert.strictEqual(context.checkin_records.length, 0);
            assert.strictEqual(context.latest_checkin, false);
        } finally {
            moment.now = originalNow;
        }
    });

    QUnit.test("Allow Gym click calls secured RPC and renders waiting response", async function (assert) {
        var original = {checkin_id: 7, version: 3};
        var waiting = {
            checkin_id: 7,
            version: 4,
            state: "waiting_rescan",
            result_code: "R1_CLASS_LATE",
            allow_gym_state: "granted",
            allow_gym_expires_at: "2099-01-01 00:00:00",
            can_cancel_allow_gym: true,
        };
        var call;
        var merged;
        var rendered = 0;
        var context = {
            _recordFromEvent: function () { return original; },
            _rpc: function (request) { call = request; return Promise.resolve(waiting); },
            _mergeAuthoritativeRecord: function (detail) { merged = detail; },
            _refreshLatest: function () {},
            _renderCheckins: function () { rendered += 1; },
        };
        await monitor.FitnessMonitorDashboard.prototype._runVersionedAction.call(
            context,
            {currentTarget: $("<button>")[0]},
            "action_allow_gym"
        );
        assert.strictEqual(call.method, "action_allow_gym");
        assert.deepEqual(call.args, [[7], 3]);
        assert.strictEqual(merged, waiting);
        assert.strictEqual(rendered, 1);
        assert.strictEqual(monitor.buildPresentation(merged, Date.now()).statusText, "Waiting for member to rescan");
        assert.notOk(monitor.buildPresentation(merged, Date.now()).isSuccess);
    });

    QUnit.test("cancel click uses displayed version", async function (assert) {
        var call;
        var context = {
            _recordFromEvent: function () { return {checkin_id: 8, version: 5}; },
            _rpc: function (request) { call = request; return Promise.resolve({checkin_id: 8, version: 6}); },
            _mergeAuthoritativeRecord: function () {},
            _refreshLatest: function () {},
            _renderCheckins: function () {},
        };
        await monitor.FitnessMonitorDashboard.prototype._runVersionedAction.call(
            context,
            {currentTarget: $("<button>")[0]},
            "action_cancel_allow_gym"
        );
        assert.strictEqual(call.method, "action_cancel_allow_gym");
        assert.deepEqual(call.args, [[8], 5]);
    });

    QUnit.test("optimistic conflict reloads authoritative detail", async function (assert) {
        var reloaded = 0;
        var notification;
        var context = {
            _recordFromEvent: function () { return {checkin_id: 9, version: 2}; },
            _rpc: function () { return Promise.reject({data: {message: "This check-in changed. Refresh and try again."}}); },
            _reloadAuthoritativeRecord: function (id) { reloaded = id; return Promise.resolve(); },
            displayNotification: function (value) { notification = value; },
        };
        await monitor.FitnessMonitorDashboard.prototype._runVersionedAction.call(
            context,
            {currentTarget: $("<button>")[0]},
            "action_allow_gym"
        );
        assert.strictEqual(reloaded, 9);
        assert.strictEqual(notification.title, "Check-in changed");
        assert.strictEqual(notification.type, "warning");
    });

    QUnit.test("protected invoice rows render as table cells", function (assert) {
        var $table = monitor.buildInvoiceTable([{
            invoice_number: "INV/1",
            invoice_date: "2026-07-15",
            due_date: "2026-07-20",
            currency: "MYR",
            residual: 25.5,
            payment_state: "not_paid",
        }]);
        assert.strictEqual($table.find("tbody tr").length, 1);
        assert.strictEqual($table.find("tbody td").length, 6);
        assert.ok($table.text().indexOf("INV/1") >= 0);
    });

    QUnit.test("bus connect and disconnect switch recovery policy", function (assert) {
        var syncs = 0;
        var schedules = 0;
        var active;
        var context = {
            busConnected: false,
            busServiceConnected: false,
            syncTimeout: null,
            _updateRealtimeIndicator: function (value) { active = value; },
            _syncFromCursor: function () { syncs += 1; },
            _scheduleSync: function () { schedules += 1; },
        };
        context._runRecoverySync = monitor.FitnessMonitorDashboard.prototype._runRecoverySync;
        monitor.FitnessMonitorDashboard.prototype._onBusConnect.call(context);
        assert.ok(context.busConnected);
        assert.ok(context.busServiceConnected);
        assert.ok(active);
        assert.strictEqual(syncs, 1);
        monitor.FitnessMonitorDashboard.prototype._onBusDisconnect.call(context);
        assert.notOk(context.busConnected);
        assert.notOk(context.busServiceConnected);
        assert.notOk(active);
        assert.strictEqual(schedules, 1);
    });

    QUnit.test("already-active bus service starts live and registers connection listeners", function (assert) {
        var listeners = [];
        var active;
        var fakeBus = {
            addEventListener: function (name) { listeners.push(name); },
            removeEventListener: function () {},
            addChannel: function () {},
            deleteChannel: function () {},
        };
        var noop = function () {};
        var context = {
            env: {services: {bus_service: fakeBus}},
            channel: "kiosk.monitor.branch.2",
            notificationHandler: noop,
            busConnectHandler: noop,
            busDisconnectHandler: noop,
            onlineHandler: noop,
            _updateRealtimeIndicator: function (value) { active = value; },
            _scheduleSync: noop,
            _updateCountdowns: noop,
            _updateStaleBanner: noop,
        };
        monitor.FitnessMonitorDashboard.prototype._startLiveSync.call(context);
        clearInterval(context.countdownInterval);
        clearInterval(context.staleInterval);
        window.removeEventListener("online", noop);
        window.removeEventListener("offline", noop);
        assert.ok(context.busConnected);
        assert.ok(context.busServiceConnected);
        assert.ok(active);
        assert.deepEqual(listeners.sort(), ["connect", "disconnect", "notification", "reconnect", "reconnecting"]);
    });

    QUnit.test("countdown zero reloads detail once", async function (assert) {
        var $root = $('<div data-checkin-id="11"><div class="o_monitor_action_area"><strong>Waiting</strong><span class="o_monitor_countdown" data-expires-at="2020-01-01 00:00:00"></span><button class="o_monitor_cancel_allow_gym"></button></div></div>');
        var reloads = 0;
        var context = {
            expiryReloaded: {},
            $: function (selector) { return $root.find(selector); },
            _reloadAuthoritativeRecord: function (id) { reloads += id === 11 ? 1 : 100; return Promise.resolve(); },
            _renderCheckins: function () {},
        };
        monitor.FitnessMonitorDashboard.prototype._updateCountdowns.call(context);
        monitor.FitnessMonitorDashboard.prototype._updateCountdowns.call(context);
        await Promise.resolve();
        assert.strictEqual(reloads, 1);
        assert.ok($root.text().indexOf("permission expired") >= 0);
        assert.ok($root.find("button").prop("disabled"));
    });

    QUnit.test("explicit refresh fences an old sync and catches up from zero", async function (assert) {
        var oldResponse = deferred();
        var resetResponse = deferred();
        var requests = [];
        var merged = [];
        var writes = [];
        var prototype = monitor.FitnessMonitorDashboard.prototype;
        var context = {
            branch_id: 2,
            cursor: 100,
            cursorStore: {
                clear: function () {},
                write: function (branchId, sequence) { writes.push([branchId, sequence]); },
            },
            recordsById: {7: {checkin_id: 7}},
            syncPromise: null,
            syncGeneration: 0,
            destroyed: false,
            errorCount: 0,
            _rpc: function (request) {
                requests.push(request);
                return requests.length === 1 ? oldResponse.promise : resetResponse.promise;
            },
            _loadQueue: function () { return Promise.resolve(); },
            _mergeAuthoritativeRecord: function (record) { merged.push(record.sync_sequence); return true; },
            _refreshLatest: function () {},
            _renderCheckins: function () {},
            _updateRealtimeIndicator: function () {},
            _updateStaleBanner: function () {},
            _scheduleSync: function () {},
        };
        context._syncFromCursor = prototype._syncFromCursor;

        var oldSync = context._syncFromCursor();
        var refresh = prototype._onReloadCheckins.call(context);
        await flushPromises();

        assert.deepEqual(requests.map(function (request) { return request.args[1]; }), [100, 0], "refresh starts an independent from-zero generation");
        oldResponse.resolve({
            items: [{checkin_id: 99, branch_id: 2, sync_sequence: 101, version: 1}],
            next_sequence: 101,
            has_more: false,
        });
        if (requests.length > 1) {
            resetResponse.resolve({
                items: [{checkin_id: 1, branch_id: 2, sync_sequence: 1, version: 1}],
                next_sequence: 1,
                has_more: false,
            });
        }
        await oldSync.catch(function () {});
        await refresh.catch(function () {});

        assert.deepEqual(merged, [1], "obsolete response is discarded before merge");
        assert.strictEqual(context.cursor, 1, "cursor reflects the from-zero history");
        assert.deepEqual(writes, [[2, 1]], "only the current generation is persisted");
    });

    QUnit.test("bus bursts coalesce detail hydration to one in-flight and one latest follow-up", async function (assert) {
        var first = deferred();
        var second = deferred();
        var calls = [];
        var mergedNames = [];
        var prototype = monitor.FitnessMonitorDashboard.prototype;
        var context = {
            branch_id: 2,
            cursor: 0,
            recordsById: {},
            destroyed: false,
            detailHydrationsById: {},
            pendingInvalidationsById: {},
            _rpc: function (request) {
                calls.push(request);
                return calls.length === 1 ? first.promise : second.promise;
            },
            _mergeAuthoritativeRecord: function (detail) { mergedNames.push(detail.member_name); return true; },
            _refreshLatest: function () {},
            _renderCheckins: function () {},
            _syncFromCursor: function () { return Promise.resolve(); },
        };
        context._drainDetailHydration = prototype._drainDetailHydration;
        context._scheduleAuthoritativeRender = prototype._scheduleAuthoritativeRender;
        context._runRecoverySync = prototype._runRecoverySync;

        prototype._onBusNotification.call(context, {detail: [2, 3, 4].map(function (version) {
            return {
                type: "kiosk_monitor_checkin",
                payload: {
                    branch_id: 2,
                    checkin_id: 7,
                    checkin_uuid: "opaque",
                    state: "waiting_rescan",
                    sync_sequence: version,
                    version: version,
                },
            };
        })});
        assert.strictEqual(calls.length, 1, "the burst starts one detail request");

        first.resolve({checkin_id: 7, branch_id: 2, sync_sequence: 2, version: 2, member_name: "authoritative-v2"});
        await flushPromises();
        assert.strictEqual(calls.length, 2, "only the newest pending invalidation causes a follow-up");
        second.resolve({checkin_id: 7, branch_id: 2, sync_sequence: 4, version: 4, member_name: "authoritative-v4"});
        await flushPromises();

        assert.deepEqual(mergedNames, ["authoritative-v2", "authoritative-v4"]);
        assert.notOk(mergedNames.some(function (name) { return name === "opaque"; }), "bus payload values are never rendered");
    });

    QUnit.test("destroyed monitor discards pending detail hydration callbacks", async function (assert) {
        var response = deferred();
        var rendered = 0;
        var prototype = monitor.FitnessMonitorDashboard.prototype;
        var context = {
            branch_id: 2,
            cursor: 0,
            recordsById: {},
            destroyed: false,
            detailHydrationsById: {},
            pendingInvalidationsById: {},
            _rpc: function () { return response.promise; },
            _mergeAuthoritativeRecord: function () { rendered += 100; return true; },
            _refreshLatest: function () { rendered += 10; },
            _renderCheckins: function () { rendered += 1; },
            _syncFromCursor: function () { return Promise.resolve(); },
        };
        context._drainDetailHydration = prototype._drainDetailHydration;
        context._scheduleAuthoritativeRender = prototype._scheduleAuthoritativeRender;
        context._runRecoverySync = prototype._runRecoverySync;
        prototype._onBusNotification.call(context, {detail: [{
            type: "kiosk_monitor_checkin",
            payload: {branch_id: 2, checkin_id: 8, checkin_uuid: "opaque", state: "blocked", sync_sequence: 2, version: 2},
        }]});
        context.destroyed = true;
        response.resolve({checkin_id: 8, branch_id: 2, sync_sequence: 2, version: 2});
        await flushPromises();
        assert.strictEqual(rendered, 0);
    });

    QUnit.test("detail hydration for multiple check-ins batches one render", async function (assert) {
        var responses = {21: deferred(), 22: deferred()};
        var renders = 0;
        var prototype = monitor.FitnessMonitorDashboard.prototype;
        var context = {
            branch_id: 2,
            cursor: 0,
            recordsById: {},
            destroyed: false,
            syncGeneration: 0,
            detailHydrationsById: {},
            pendingInvalidationsById: {},
            _rpc: function (request) { return responses[request.args[0][0]].promise; },
            _mergeAuthoritativeRecord: function (detail) { context.recordsById[detail.checkin_id] = detail; return true; },
            _refreshLatest: function () {},
            _renderCheckins: function () { renders += 1; },
            _syncFromCursor: function () { return Promise.resolve(); },
        };
        context._drainDetailHydration = prototype._drainDetailHydration;
        context._scheduleAuthoritativeRender = prototype._scheduleAuthoritativeRender;
        context._runRecoverySync = prototype._runRecoverySync;
        prototype._onBusNotification.call(context, {detail: [21, 22].map(function (checkinId) {
            return {
                type: "kiosk_monitor_checkin",
                payload: {branch_id: 2, checkin_id: checkinId, checkin_uuid: "opaque-" + checkinId, state: "blocked", sync_sequence: checkinId, version: 1},
            };
        })});
        responses[21].resolve({checkin_id: 21, branch_id: 2, sync_sequence: 21, version: 1});
        responses[22].resolve({checkin_id: 22, branch_id: 2, sync_sequence: 22, version: 1});
        await flushPromises();
        assert.strictEqual(renders, 1);
    });

    QUnit.test("recovery entry points consume expected sync failures", async function (assert) {
        var caught = 0;
        var scheduled;
        var originalSetTimeout = window.setTimeout;
        var rejection = {
            catch: function (handler) {
                caught += 1;
                handler(new Error("offline"));
                return Promise.resolve();
            },
        };
        var context = {
            busConnected: false,
            syncTimeout: null,
            errorCount: 0,
            destroyed: false,
            _updateRealtimeIndicator: function () {},
            _syncFromCursor: function () { return rejection; },
            _scheduleSync: monitor.FitnessMonitorDashboard.prototype._scheduleSync,
        };
        context._runRecoverySync = monitor.FitnessMonitorDashboard.prototype._runRecoverySync;
        try {
            window.setTimeout = function (callback) { scheduled = callback; return 1; };
            monitor.FitnessMonitorDashboard.prototype._onBusConnect.call(context);
            context._scheduleSync.call(context);
            scheduled();
        } finally {
            window.setTimeout = originalSetTimeout;
        }
        await flushPromises();
        assert.strictEqual(caught, 2, "connect and polling callbacks consume the rejecting promise");
    });

    QUnit.test("successful sync restores a still-connected bus after one RPC failure", async function (assert) {
        var active = true;
        var staleUpdates = 0;
        var rpcCalls = 0;
        var delays = [];
        var originalSetTimeout = window.setTimeout;
        var originalRandom = Math.random;
        var prototype = monitor.FitnessMonitorDashboard.prototype;
        var context = {
            branch_id: 2,
            cursor: 0,
            cursorStore: {write: function () {}},
            recordsById: {},
            syncPromise: null,
            syncFlight: null,
            syncGeneration: 0,
            destroyed: false,
            busConnected: true,
            busServiceConnected: true,
            errorCount: 0,
            _rpc: function () {
                rpcCalls += 1;
                return rpcCalls === 1 ?
                    Promise.reject(new Error("offline")) :
                    Promise.resolve({items: [], next_sequence: 0, has_more: false});
            },
            _updateRealtimeIndicator: function (value) { active = value; },
            _updateStaleBanner: function () { staleUpdates += 1; },
            _refreshLatest: function () {},
            _renderCheckins: function () {},
        };
        context._scheduleSync = prototype._scheduleSync;
        context._runRecoverySync = prototype._runRecoverySync;
        try {
            Math.random = function () { return 0; };
            window.setTimeout = function (callback, delay) { delays.push(delay); return delays.length; };
            await prototype._syncFromCursor.call(context).catch(function () {});
            assert.notOk(context.busConnected, "the failed RPC marks live sync offline");
            assert.notOk(active);
            assert.strictEqual(context.errorCount, 1);

            await prototype._syncFromCursor.call(context);
        } finally {
            window.setTimeout = originalSetTimeout;
            Math.random = originalRandom;
        }
        assert.ok(context.busConnected, "authoritative success restores the still-connected bus");
        assert.ok(active, "the realtime indicator is active again");
        assert.strictEqual(context.errorCount, 0);
        assert.ok(context.lastSuccessfulSyncAt > 0);
        assert.strictEqual(staleUpdates, 2, "failure and recovery both refresh stale state");
        assert.deepEqual(delays, [6000, 15000], "recovery returns polling to connected cadence");
    });

    QUnit.test("successful sync does not fake a genuinely disconnected bus", async function (assert) {
        var active = false;
        var delay;
        var originalSetTimeout = window.setTimeout;
        var originalRandom = Math.random;
        var prototype = monitor.FitnessMonitorDashboard.prototype;
        var context = {
            branch_id: 2,
            cursor: 0,
            cursorStore: {write: function () {}},
            recordsById: {},
            syncFlight: null,
            syncGeneration: 0,
            destroyed: false,
            busConnected: false,
            busServiceConnected: false,
            errorCount: 1,
            _rpc: function () { return Promise.resolve({items: [], next_sequence: 0, has_more: false}); },
            _updateRealtimeIndicator: function (value) { active = value; },
            _updateStaleBanner: function () {},
            _refreshLatest: function () {},
            _renderCheckins: function () {},
        };
        context._scheduleSync = prototype._scheduleSync;
        context._runRecoverySync = prototype._runRecoverySync;
        try {
            Math.random = function () { return 0; };
            window.setTimeout = function (callback, scheduledDelay) { delay = scheduledDelay; return 1; };
            await prototype._syncFromCursor.call(context);
        } finally {
            window.setTimeout = originalSetTimeout;
            Math.random = originalRandom;
        }
        assert.notOk(context.busConnected);
        assert.notOk(active);
        assert.strictEqual(delay, 3000, "genuine disconnect keeps recovery cadence");
    });

    QUnit.test("invoice denial and transport failures show only privacy-safe feedback", async function (assert) {
        var errors = [
            {data: {name: "odoo.exceptions.AccessError", message: "secret record rule details"}},
            new Error("private upstream response"),
        ];
        for (var index = 0; index < errors.length; index += 1) {
            var notification;
            var context = {
                _recordFromEvent: function () { return {checkin_id: 9, can_view_financial_details: true}; },
                _rpc: function () { return Promise.reject(errors[index]); },
                displayNotification: function (value) { notification = value; },
            };
            await monitor.FitnessMonitorDashboard.prototype._onViewInvoiceDetails.call(
                context,
                {currentTarget: $("<button>")[0]}
            );
            assert.strictEqual(notification.title, "Invoice details unavailable");
            assert.strictEqual(notification.type, "warning");
            assert.notOk(JSON.stringify(notification).indexOf("secret") >= 0);
            assert.notOk(JSON.stringify(notification).indexOf("private") >= 0);
        }
    });

    QUnit.test("alert acknowledgement merges the returned parent revision after a race", async function (assert) {
        var response = deferred();
        var oldRecord = {checkin_id: 12, alerts: [{id: 4, acknowledged: false}]};
        var currentRecord = {checkin_id: 12, alerts: [{id: 4, acknowledged: false}, {id: 5, acknowledged: false}]};
        var merged;
        var context = {
            recordsById: {12: oldRecord},
            _recordFromEvent: function () { return oldRecord; },
            _rpc: function () { return response.promise; },
            _mergeAuthoritativeRecord: function (detail) { merged = detail; },
            _refreshLatest: function () {},
            _renderCheckins: function () {},
        };
        var promise = monitor.FitnessMonitorDashboard.prototype._onAcknowledgeAlert.call(context, {
            currentTarget: $('<button data-checkin-id="12" data-alert-id="4">')[0],
        });
        context.recordsById[12] = currentRecord;
        response.resolve({
            checkin_id: 12,
            version: 2,
            sync_sequence: 9,
            alerts: [{id: 4, acknowledged: true}, {id: 5, acknowledged: false}],
        });
        await promise;
        assert.strictEqual(merged.version, 2);
        assert.ok(merged.alerts[0].acknowledged);
        assert.strictEqual(merged.alerts.length, 2, "the parent response retains authoritative alerts");
    });

    QUnit.test("alert acknowledgement failures are handled without losing the alert", async function (assert) {
        var notification;
        var record = {checkin_id: 13, alerts: [{id: 6, acknowledged: false}]};
        var context = {
            recordsById: {13: record},
            _recordFromEvent: function () { return record; },
            _rpc: function () { return Promise.reject(new Error("server detail")); },
            displayNotification: function (value) { notification = value; },
        };
        await monitor.FitnessMonitorDashboard.prototype._onAcknowledgeAlert.call(context, {
            currentTarget: $('<button data-checkin-id="13" data-alert-id="6">')[0],
        });
        assert.notOk(record.alerts[0].acknowledged);
        assert.strictEqual(notification.title, "Alert not acknowledged");
        assert.notOk(JSON.stringify(notification).indexOf("server detail") >= 0);
    });

    QUnit.test("Odoo naive UTC scan and class times convert to a non-UTC timezone", function (assert) {
        var formatter = monitor.FitnessMonitorDashboard.prototype._formatDisplayTime;
        var context = {userTimezone: "Asia/Kuala_Lumpur"};
        assert.strictEqual(formatter.call(context, "2026-07-15 12:00:00"), "15 Jul 2026, 8:00 PM", "scan time converts from UTC");
        assert.strictEqual(formatter.call(context, "2026-07-15 01:30:00"), "15 Jul 2026, 9:30 AM", "class start converts from UTC");
    });
});
