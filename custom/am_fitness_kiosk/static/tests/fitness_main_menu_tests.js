odoo.define("am_fitness_kiosk.fitness_main_menu_tests", function (require) {
    "use strict";

    var FitnessMainMenu = require("am_fitness_kiosk.fitness_main_menu");
    var FitnessCheckinResults = require("am_fitness_kiosk.fitness_checkin_results");
    var PublicKioskRoot = require("am_fitness_kiosk.public_kiosk_bootstrap");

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

    function typePhysicalScan(scanner, payload) {
        payload.split("").forEach(function (key) {
            scanner._handleScannerKeyDown({key: key, target: {}});
        });
        scanner._handleScannerKeyDown({
            key: "Enter",
            target: {},
            cancelable: true,
            preventDefault: function () {},
        });
        return scanner._testScanPromise;
    }

    function makeScanner(options) {
        options = options || {};
        var generated = 0;
        var rpcCalls = [];
        var actions = [];
        var scanner = {
            _scannerBuffer: "",
            _scannerLastKeyTime: 0,
            _scannerIdleResetMs: 500,
            _scannerMaxPayloadLength: 512,
            _scannerProcessing: false,
            company_image_url: "/logo",
            _generateRequestId: function () {
                generated += 1;
                return "request-" + generated;
            },
            _rpc: function (params) {
                rpcCalls.push(params);
                return options.rpc(params, rpcCalls.length);
            },
            _showVerifyingOverlay: function () {},
            _hideVerifyingOverlay: function () {},
            _showKioskScanError: function () {},
            _resetScannerBuffer: FitnessMainMenu.prototype._resetScannerBuffer,
            _createScanAttempt: FitnessMainMenu.prototype._createScanAttempt,
            _submitCheckinAttempt: FitnessMainMenu.prototype._submitCheckinAttempt,
            _isRetryableTransportError: FitnessMainMenu.prototype._isRetryableTransportError,
            do_action: function (action) { actions.push(action); },
        };
        return {
            scanner: scanner,
            rpcCalls: rpcCalls,
            actions: actions,
            generated: function () { return generated; },
        };
    }

    QUnit.module("Amore fitness kiosk scan identity");

    QUnit.test("one physical scan creates one UUID and preserves the QR flow", async function (assert) {
        var harness = makeScanner({
            rpc: function (params) {
                if (params.method === "kiosk_decrypt_qr_payload") {
                    return Promise.resolve({
                        success: true,
                        decrypted_data: {latitude: "1.25", longitude: "103.75"},
                    });
                }
                return Promise.resolve({checkin_id: 7, status: "success", message: "Check-in successful."});
            },
        });

        await FitnessMainMenu.prototype._processHardwareScan.call(harness.scanner, "opaque-token");

        assert.strictEqual(harness.generated(), 1, "the physical event creates one UUID");
        assert.deepEqual(harness.rpcCalls[0].args, ["opaque-token"], "decrypt receives only the original token");
        assert.deepEqual(
            harness.rpcCalls[1].args,
            ["opaque-token", 1.25, 103.75, "request-1"],
            "the action request carries the opaque token, coordinates, and UUID"
        );
        assert.deepEqual(
            harness.actions[0].params.results,
            {checkin_id: 7, status: "success", message: "Check-in successful."},
            "the safe projection is passed through unchanged"
        );
    });

    QUnit.test("one retryable action failure reuses the byte-identical UUID", async function (assert) {
        var actionCalls = [];
        var harness = makeScanner({
            rpc: function (params) {
                if (params.method === "kiosk_decrypt_qr_payload") {
                    return Promise.resolve({
                        success: true,
                        decrypted_data: {latitude: 1.3, longitude: 103.8},
                    });
                }
                actionCalls.push(params.args.slice());
                if (actionCalls.length === 1) {
                    return Promise.reject({
                        message: {
                            code: -32098,
                            message: "XmlHttpRequestError error",
                            data: {type: "xhrerror"},
                        },
                        event: {},
                    });
                }
                return Promise.resolve({checkin_id: 8, status: "success", message: "Check-in successful."});
            },
        });

        await FitnessMainMenu.prototype._processHardwareScan.call(harness.scanner, "retry-token");

        assert.strictEqual(actionCalls.length, 2, "the action request is retried only once");
        assert.deepEqual(actionCalls[1], actionCalls[0], "retry arguments are byte-identical");
        assert.strictEqual(actionCalls[0][3], "request-1", "both attempts use the physical scan UUID");
        assert.strictEqual(harness.generated(), 1, "retry does not generate another UUID");
    });

    QUnit.test("in-flight keyboard callbacks are ignored without buffering or duplicate RPC", async function (assert) {
        var pending = deferred();
        var harness = makeScanner({
            rpc: function (params) {
                if (params.method === "kiosk_decrypt_qr_payload") {
                    return pending.promise;
                }
                return Promise.resolve({checkin_id: 9, status: "success", message: "Check-in successful."});
            },
        });
        var first = FitnessMainMenu.prototype._processHardwareScan.call(harness.scanner, "first-token");
        FitnessMainMenu.prototype._handleScannerKeyDown.call(harness.scanner, {key: "X", target: {}});
        FitnessMainMenu.prototype._handleScannerKeyDown.call(harness.scanner, {key: "Enter", target: {}, cancelable: true, preventDefault: function () {}});
        var duplicate = FitnessMainMenu.prototype._processHardwareScan.call(harness.scanner, "duplicate-token");

        assert.strictEqual(harness.scanner._scannerBuffer, "", "no in-flight input is buffered");
        assert.strictEqual(duplicate, false, "duplicate callback is rejected at the processing gate");
        assert.strictEqual(harness.rpcCalls.length, 1, "only the original decrypt request exists");

        pending.resolve({
            success: true,
            decrypted_data: {latitude: 1.3, longitude: 103.8},
        });
        await first;
    });

    QUnit.test("R1 timeout destroys and remounts before a physical rescan creates a new UUID", async function (assert) {
        var originalKiosk = window.amoreKiosk;
        var originalRpc = FitnessMainMenu.prototype._rpc;
        var originalGenerate = FitnessMainMenu.prototype._generateRequestId;
        var originalProcess = FitnessMainMenu.prototype._processHardwareScan;
        var originalMainClock = FitnessMainMenu.prototype._startMainMenuClock;
        var originalResultClock = FitnessCheckinResults.prototype._startResultClock;
        var originalSetInterval = window.setInterval;
        var originalClearInterval = window.clearInterval;
        var generated = 0;
        var actionIds = [];
        var timerCallbacks = [];
        var root;

        window.amoreKiosk = {registry: "PUBLIC-QUNIT", company: {logo_url: "/logo"}};
        window.setInterval = function (callback) {
            timerCallbacks.push(callback);
            return timerCallbacks.length;
        };
        window.clearInterval = function () {};
        FitnessMainMenu.prototype._startMainMenuClock = function () {};
        FitnessCheckinResults.prototype._startResultClock = function () {};
        FitnessMainMenu.prototype._generateRequestId = function () {
            generated += 1;
            return "lifecycle-request-" + generated;
        };
        FitnessMainMenu.prototype._processHardwareScan = function (payload) {
            this._testScanPromise = originalProcess.call(this, payload);
            return this._testScanPromise;
        };
        FitnessMainMenu.prototype._rpc = function (params) {
            if (params.method === "search_read") {
                return Promise.resolve([]);
            }
            if (params.method === "get_current_company_info") {
                return Promise.resolve({id: 1, name: "Public QUnit", logo_url: "/logo"});
            }
            if (params.method === "kiosk_decrypt_qr_payload") {
                return Promise.resolve({
                    success: true,
                    decrypted_data: {latitude: 1.3, longitude: 103.8},
                });
            }
            actionIds.push(params.args[3]);
            if (actionIds.length === 1) {
                return Promise.reject({
                    message: {
                        code: -32098,
                        message: "XmlHttpRequestError error",
                        data: {type: "xhrerror"},
                    },
                    event: {},
                });
            }
            if (actionIds.length === 2) {
                return Promise.resolve({
                    checkin_id: 10,
                    status: "blocked",
                    message: "Please contact the front desk for assistance.",
                });
            }
            return Promise.resolve({
                checkin_id: 10,
                status: "success",
                message: "Check-in successful.",
            });
        };

        try {
            var $root = $(
                '<div><div class="o_amore_public_kiosk_mount"></div>' +
                '<div class="o_amore_public_kiosk_notifications"></div></div>'
            ).appendTo($("#qunit-fixture"));
            root = new PublicKioskRoot(null);
            root.setElement($root);
            await root.start();
            var firstScanner = root.currentWidget;

            await typePhysicalScan(firstScanner, "initial-token");
            var resultWidget = root.currentWidget;

            assert.ok(firstScanner.isDestroyed(), "result routing destroys the first scanner");
            assert.ok(resultWidget instanceof FitnessCheckinResults, "R1 mounts the safe result widget");
            assert.deepEqual(
                actionIds,
                ["lifecycle-request-1", "lifecycle-request-1"],
                "the mounted attempt reuses one UUID for its transport retry"
            );

            resultWidget.timeRemaining = 1;
            timerCallbacks[0]();
            await flushPromises();
            await flushPromises();
            var secondScanner = root.currentWidget;

            assert.ok(resultWidget.isDestroyed(), "the timeout destroys the R1 result widget");
            assert.ok(secondScanner instanceof FitnessMainMenu, "the router remounts a fresh scanner");
            assert.strictEqual(actionIds.length, 2, "reset alone never submits or resumes the scan");

            await typePhysicalScan(secondScanner, "physical-rescan-token");

            assert.strictEqual(actionIds[2], "lifecycle-request-2", "the new key sequence creates a new UUID");
            assert.strictEqual(generated, 2, "only the two physical scans generate UUIDs");
        } finally {
            if (root) {
                root.destroy();
            }
            window.amoreKiosk = originalKiosk;
            window.setInterval = originalSetInterval;
            window.clearInterval = originalClearInterval;
            FitnessMainMenu.prototype._rpc = originalRpc;
            FitnessMainMenu.prototype._generateRequestId = originalGenerate;
            FitnessMainMenu.prototype._processHardwareScan = originalProcess;
            FitnessMainMenu.prototype._startMainMenuClock = originalMainClock;
            FitnessCheckinResults.prototype._startResultClock = originalResultClock;
        }
    });

    QUnit.test("terminal server and application errors are not retried", async function (assert) {
        var actionCount = 0;
        var harness = makeScanner({
            rpc: function (params) {
                if (params.method === "kiosk_decrypt_qr_payload") {
                    return Promise.resolve({success: true, decrypted_data: {latitude: 1, longitude: 2}});
                }
                actionCount += 1;
                return Promise.reject({
                    message: {
                        code: 200,
                        message: "Odoo Server Error",
                        data: {name: "odoo.exceptions.ValidationError"},
                    },
                    event: {},
                });
            },
        });

        await FitnessMainMenu.prototype._processHardwareScan.call(harness.scanner, "terminal-token");

        assert.strictEqual(actionCount, 1);
        assert.notOk(harness.scanner._scannerProcessing, "the attempt is released after terminal handling");
    });

    QUnit.test("authenticated legacy result remains compatible with the active backend action", async function (assert) {
        var harness = makeScanner({
            rpc: function (params) {
                if (params.method === "kiosk_decrypt_qr_payload") {
                    return Promise.resolve({
                        success: true,
                        decrypted_data: {latitude: 1.3, longitude: 103.8},
                    });
                }
                return Promise.resolve({
                    success: true,
                    result: {member_name: "Legacy Member", activities: []},
                });
            },
        });

        await FitnessMainMenu.prototype._processHardwareScan.call(harness.scanner, "legacy-token");

        assert.strictEqual(harness.actions.length, 1, "legacy backend success still navigates");
        assert.deepEqual(
            harness.actions[0].params.results,
            {member_name: "Legacy Member", activities: []},
            "the established legacy result shape is preserved outside the public route"
        );
    });

    QUnit.module("Amore fitness kiosk safe results");

    QUnit.test("blocked R1 renders only the exact public assistance message", async function (assert) {
        var widget = new FitnessCheckinResults(null, {
            params: {
                results: {checkin_id: 11, status: "blocked", message: "Please contact the front desk for assistance."},
                company_image_url: "/logo",
            },
        });
        await widget.appendTo($("#qunit-fixture"));
        var text = widget.$el.text();

        assert.ok(widget.isSafeResult);
        assert.ok(text.includes("Please contact the front desk for assistance."));
        assert.notOk(/member|membership|class|staff|allow gym|invoice|package|locker|referral/i.test(text));
        widget.destroy();
    });

    QUnit.test("safe result auto-resets once and makes no polling RPC", function (assert) {
        var originalSetInterval = window.setInterval;
        var originalClearInterval = window.clearInterval;
        var intervalCallback;
        window.setInterval = function (callback) {
            intervalCallback = callback;
            return 1;
        };
        window.clearInterval = function () {};
        var actions = [];
        var rpcCount = 0;
        var widget = new FitnessCheckinResults(null, {
            params: {
                results: {checkin_id: 12, status: "blocked", message: "Please contact the front desk for assistance."},
                redirectDelay: 15000,
                company_image_url: "/logo",
            },
        });
        widget.$ = function () { return $(); };
        widget.do_action = function (action) { actions.push(action); };
        widget._rpc = function () { rpcCount += 1; };

        widget._startAutoRedirect();
        for (var index = 0; index < 30; index++) {
            intervalCallback();
        }

        assert.ok(widget.autoRedirect, "safe results use the normal reset timeout");
        assert.strictEqual(actions.length, 1, "the timer returns to scan-ready exactly once");
        assert.strictEqual(actions[0].tag, "fitness_main_menu");
        assert.strictEqual(rpcCount, 0, "the reset timer never polls or auto-submits");
        widget.destroy();
        window.setInterval = originalSetInterval;
        window.clearInterval = originalClearInterval;
    });

    QUnit.test("manual Done cancels reset and returns exactly once", function (assert) {
        var originalSetInterval = window.setInterval;
        var originalClearInterval = window.clearInterval;
        var intervalCallback;
        window.setInterval = function (callback) {
            intervalCallback = callback;
            return 1;
        };
        window.clearInterval = function () {};
        var actions = [];
        var widget = new FitnessCheckinResults(null, {
            params: {
                results: {checkin_id: 13, status: "success", message: "Check-in successful."},
                redirectDelay: 15000,
                company_image_url: "/logo",
            },
        });
        widget.$ = function () { return $(); };
        widget.do_action = function (action) { actions.push(action); };

        widget._startAutoRedirect();
        widget._onClickDismiss();
        widget._onClickDismiss();
        for (var index = 0; index < 15; index++) {
            intervalCallback();
        }

        assert.strictEqual(actions.length, 1);
        assert.strictEqual(actions[0].tag, "fitness_main_menu");
        assert.strictEqual(widget.redirectTimer, null, "the reset timer is cleared");
        widget.destroy();
        window.setInterval = originalSetInterval;
        window.clearInterval = originalClearInterval;
    });
});
