odoo.define('am_fitness_monitor.kiosk_monitor', function (require) {
    "use strict";

    var AbstractAction = require('web.AbstractAction');
    var core = require('web.core');
    var session = require('web.session');
    var Dialog = require('web.Dialog');
    var _t = core._t;

    var CONNECTED_MAX_POLL_MS = 30000;
    var MISSED_POLLS_BEFORE_STALE = 3;
    var ALERT_SUMMARY_WINDOW_HOURS = 24;
    var DEFAULT_MONITOR_POLICY = Object.freeze({
        activeHours: 24,
        pageSize: 200,
    });
    var LIVE_SYNC_POLICY = Object.freeze({
        connectedMinMs: 15000,
        connectedMaxMs: CONNECTED_MAX_POLL_MS,
        disconnectedMinMs: 3000,
        disconnectedMaxMs: 5000,
        maxErrorBackoffMs: 60000,
        missedPollsBeforeStale: MISSED_POLLS_BEFORE_STALE,
        staleAfterMs: CONNECTED_MAX_POLL_MS * MISSED_POLLS_BEFORE_STALE,
        queueLimit: 100,
    });
    var BUS_PAYLOAD_KEYS = [
        'branch_id', 'checkin_id', 'checkin_uuid', 'state', 'sync_sequence', 'version'
    ];
    var ALERT_TITLES = Object.freeze({
        R1: 'Late class arrival',
        O1: 'Outstanding invoice',
        O2: 'Member birthday',
        O3: 'Low package balance',
        O4: 'Locker Expiring',
        O5: 'First package use',
        O6: 'Refeerral',
    });
    var HIDDEN_ALERT_BADGES = Object.freeze({R1: true, O1: true, O2: true});
    var HIDDEN_ALERT_DETAIL_KEYS = Object.freeze({
        class_start_at: true,
        minutes_late: true,
    });

    function asInteger(value) {
        var parsed = Number(value);
        return Number.isInteger(parsed) ? parsed : 0;
    }

    function getAlertTitle(alert) {
        return ALERT_TITLES[alert && alert.code] || 'Member alert';
    }

    function prototypeIcon(name, className) {
        var iconNames = {
            'map-marker': 'pin',
            'clock-o': 'clock',
            'user-o': 'user',
            'cube': 'box',
            'credit-card': 'wallet',
        };
        var svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        var use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
        use.setAttribute('href', '#i-' + (iconNames[name] || name));
        return $(svg)
            .addClass('o_monitor_svg ' + (className || ''))
            .attr('viewBox', '0 0 24 24')
            .append(use);
    }

    function avatarInitials(record) {
        var name = (record && record.member_name) || '';
        var parts = name.trim().split(/\s+/).filter(Boolean);
        if (!parts.length) {
            return 'M';
        }
        if (parts.length === 1) {
            return parts[0].slice(0, 2).toUpperCase();
        }
        return (parts[0].charAt(0) + parts[1].charAt(0)).toUpperCase();
    }

    function appendAvatar($container, record, sizeClass) {
        var $frame = $('<div class="o_monitor_avatar_frame">')
            .addClass(sizeClass || '')
            .appendTo($container);
        $('<div class="o_monitor_avatar_fallback">')
            .text(avatarInitials(record))
            .appendTo($frame);
        var imageUrl = record && record.member_id ?
            '/web/image?model=res.partner&id=' + record.member_id + '&field=image_1920' : '';
        if (!imageUrl) {
            $frame.addClass('is-fallback');
            return $frame;
        }
        $('<img>')
            .attr('src', imageUrl)
            .attr('alt', record.member_name || 'Member')
            .on('load', function () {
                $frame.addClass('has-image');
            })
            .on('error', function () {
                $frame.addClass('is-fallback');
            })
            .appendTo($frame);
        return $frame;
    }

    function formatSummaryPercent(count, total) {
        return total ? ((count / total) * 100) : 0;
    }

    function alertIconName(alert) {
        return ({O1: 'file', O2: 'gift', O3: 'info', O4: 'locker', O5: 'star', O6: 'gift'})[
            alert && alert.code
        ] || 'alert';
    }

    function getActivityTypeLabel(activity) {
        return activity && activity.type === 'pt' ? 'Personal Training' : 'Class';
    }

    function normalizeMonitorPolicy(policy) {
        var activeHours = asInteger(policy && policy.active_hours);
        var pageSize = asInteger(policy && policy.page_size);
        if (activeHours < 1 || pageSize < 1 || pageSize > 500) {
            throw new Error('The monitor returned an invalid monitor policy.');
        }
        return {activeHours: activeHours, pageSize: pageSize};
    }

    function CursorStore(storage, database, uid) {
        this.storage = storage;
        this.database = database || '';
        this.uid = asInteger(uid);
    }

    CursorStore.prototype._key = function (branchId) {
        return 'amore.kiosk.monitor.cursor.' + asInteger(branchId);
    };

    CursorStore.prototype.read = function (branchId) {
        var key = this._key(branchId);
        var raw;
        try {
            raw = this.storage.getItem(key);
            if (!raw) {
                return 0;
            }
            var envelope = JSON.parse(raw);
            if (envelope.database !== this.database || asInteger(envelope.uid) !== this.uid) {
                this.storage.removeItem(key);
                return 0;
            }
            return Math.max(asInteger(envelope.sequence), 0);
        } catch (error) {
            this.storage.removeItem(key);
            return 0;
        }
    };

    CursorStore.prototype.write = function (branchId, sequence) {
        this.storage.setItem(this._key(branchId), JSON.stringify({
            database: this.database,
            uid: this.uid,
            sequence: Math.max(asInteger(sequence), 0),
        }));
    };

    CursorStore.prototype.clear = function (branchId) {
        this.storage.removeItem(this._key(branchId));
    };

    function buildMonitorBranches(userCompanies, allowedCompanyIds) {
        var allowedCompanies = (userCompanies || {}).allowed_companies || {};
        var seen = {};
        var activeId = asInteger((allowedCompanyIds || [])[0]);
        var orderedIds = _.compact(_.map(allowedCompanyIds || [], function (value) {
            var id = asInteger(value);
            if (!id || seen[id] || !allowedCompanies[id]) {
                return false;
            }
            seen[id] = true;
            return id;
        }));
        var remainingIds = _.compact(_.map(Object.keys(allowedCompanies), function (value) {
            var id = asInteger(value);
            return id && !seen[id] ? id : false;
        })).sort(function (left, right) {
            var leftName = allowedCompanies[left].name || '';
            var rightName = allowedCompanies[right].name || '';
            return leftName.localeCompare(rightName) || left - right;
        });
        return _.map(orderedIds.concat(remainingIds), function (id) {
            var company = allowedCompanies[id];
            return {
                id: id,
                name: company.name || '',
                code: company.company_registry || company.code || '',
                is_current: id === activeId,
            };
        });
    }

    function isNewerRecord(current, incoming) {
        if (!incoming) {
            return false;
        }
        if (!current) {
            return true;
        }
        var currentSequence = asInteger(current.sync_sequence);
        var incomingSequence = asInteger(incoming.sync_sequence);
        var currentVersion = asInteger(current.version);
        var incomingVersion = asInteger(incoming.version);
        if (incomingSequence < currentSequence || incomingVersion < currentVersion) {
            return false;
        }
        if (incomingSequence > currentSequence) {
            return true;
        }
        return incomingVersion > currentVersion;
    }

    function validateSyncPage(page, cursor, branchId) {
        if (!page || !Array.isArray(page.items) || asInteger(page.next_sequence) < cursor) {
            throw new Error('The monitor returned an invalid synchronization page.');
        }
        var nextSequence = asInteger(page.next_sequence);
        var previousSequence = cursor;
        _.each(page.items, function (item) {
            var sequence = asInteger(item && item.sync_sequence);
            if (!item || !asInteger(item.checkin_id) ||
                    asInteger(item.branch_id) !== asInteger(branchId) ||
                    !asInteger(item.version) || sequence <= cursor ||
                    sequence < previousSequence || sequence > nextSequence) {
                throw new Error('The monitor synchronization page contains an invalid record.');
            }
            previousSequence = sequence;
        });
        if ((page.items.length && previousSequence !== nextSequence) ||
                (!page.items.length && nextSequence !== cursor)) {
            throw new Error('The monitor synchronization page contains an invalid record.');
        }
        if (page.has_more === true && nextSequence === cursor) {
            throw new Error('The monitor synchronization cursor did not advance.');
        }
        return {
            items: page.items,
            nextSequence: nextSequence,
            hasMore: page.has_more === true,
        };
    }

    function isAcceptedInvalidation(payload, branchId, current) {
        if (!payload || Object.keys(payload).sort().join('|') !== BUS_PAYLOAD_KEYS.join('|')) {
            return false;
        }
        if (asInteger(payload.branch_id) !== asInteger(branchId) ||
                !asInteger(payload.checkin_id) || !payload.checkin_uuid ||
                !asInteger(payload.sync_sequence) || !asInteger(payload.version)) {
            return false;
        }
        return !current || isNewerRecord(current, payload);
    }

    function buildPresentation(record, nowMs) {
        record = record || {};
        var isR1 = record.result_code === 'R1_CLASS_LATE' ||
            record.origin_block_code === 'R1_CLASS_LATE';
        var isActionableR1 = record.state === 'blocked' &&
            record.result_code === 'R1_CLASS_LATE' &&
            record.allow_gym_state === 'none';
        var waiting = record.state === 'waiting_rescan' &&
            record.allow_gym_state === 'granted';
        var expiry = record.allow_gym_expires_at ? moment.utc(record.allow_gym_expires_at) : null;
        var countdownSeconds = expiry && expiry.isValid() ?
            Math.max(0, Math.ceil((expiry.valueOf() - nowMs) / 1000)) : null;
        var waitingExpired = waiting && countdownSeconds === 0;
        var finalR1Gym = record.state === 'success' &&
            record.checkin_type === 'gym' &&
            record.result_code === 'GYM_CHECKIN_SUCCESS' &&
            record.origin_block_code === 'R1_CLASS_LATE' &&
            record.allow_gym_state === 'consumed';
        var statusText = record.state ? String(record.state).replace(/_/g, ' ') : 'Unknown';
        var status = 'warning';
        if (record.state === 'success') {
            status = 'success';
        } else if (record.state === 'failed' || (record.state === 'blocked' && !isR1)) {
            status = 'failed';
        }
        var ribbonText = status === 'success' ? 'Success' :
            (status === 'failed' ? 'Blocked' : 'Warning');
        if (isActionableR1) {
            statusText = 'Late for class';
        } else if (waitingExpired) {
            statusText = 'Allow Gym permission expired';
        } else if (waiting) {
            statusText = 'Waiting for member to rescan';
        } else if (finalR1Gym) {
            statusText = 'Gym check-in successful';
        } else if (record.state === 'success') {
            statusText = record.checkin_type === 'class' ? 'Class check-in successful' : 'Gym check-in successful';
        } else if (record.allow_gym_state === 'expired') {
            statusText = 'Allow Gym permission expired';
        }
        return {
            isR1: isR1,
            isSuccess: record.state === 'success',
            isWaiting: waiting && !waitingExpired,
            status: status,
            ribbonText: ribbonText,
            statusText: statusText,
            auditText: finalR1Gym ? 'Originally blocked: late for class' : '',
            showAllowGym: isActionableR1 && record.can_allow_gym === true,
            showIneligible: isActionableR1 &&
                record.allow_gym_unavailable_reason === 'no_eligible_package',
            showCancel: waiting && !waitingExpired && record.can_cancel_allow_gym === true,
            countdownSeconds: countdownSeconds,
        };
    }

    function buildInvoiceTable(invoices) {
        var $table = $('<table class="table table-sm">');
        var $head = $('<tr>').appendTo($('<thead>').appendTo($table));
        _.each(['Invoice', 'Invoice date', 'Due date', 'Currency', 'Residual', 'Payment state'], function (label) {
            $('<th>').text(label).appendTo($head);
        });
        var $body = $('<tbody>').appendTo($table);
        _.each(invoices || [], function (invoice) {
            var $row = $('<tr>').appendTo($body);
            _.each(['invoice_number', 'invoice_date', 'due_date', 'currency', 'residual', 'payment_state'], function (key) {
                $('<td>').text(invoice[key] === false ? '-' : invoice[key]).appendTo($row);
            });
        });
        if (!invoices || !invoices.length) {
            $('<tr>').append($('<td colspan="6">').text('No live unpaid invoices found.')).appendTo($body);
        }
        return $table;
    }

    var FitnessMonitorMainMenu = AbstractAction.extend({
        contentTemplate: 'FitnessMonitorMainMenu',

        events: {
            'click .o_fitness_monitor_start_icon': '_onMonitorMode',
        },

        init: function (parent, action) {
            this._super.apply(this, arguments);
            this.partner = {
                id: session.partner_id,
                name: session.name || _t('Front Desk Staff'),
            };
        },

        start: function () {
            return this._super.apply(this, arguments);
        },

        _onMonitorMode: function() {
            this.do_action({
                type: 'ir.actions.client',
                tag: 'fitness_monitor_mode',
                params: {
                    partner: this.partner
                }
            });
        }
    });

    var FitnessMonitorMode = AbstractAction.extend({
        contentTemplate: 'FitnessMonitorMode',

        events: {
            'click .o_fitness_back_button': '_onClickBack',
            'click .o_fitness_branch_monitor': '_onStartBranchMonitor',
        },

        init: function (parent, action) {
            this._super.apply(this, arguments);
            this.partner = (action.params || {}).partner || false;
            var userCompanies = session.user_companies || {};
            var allowedCompanyIds = (session.user_context || {}).allowed_company_ids || [];
            var activeSeen = {};
            this.active_company_ids = _.compact(_.map(allowedCompanyIds, function (value) {
                var id = asInteger(value);
                if (!id || activeSeen[id]) {
                    return false;
                }
                activeSeen[id] = true;
                return id;
            }));
            this.available_branches = buildMonitorBranches(userCompanies, allowedCompanyIds);
            this.branch_id = this.available_branches.length ? this.available_branches[0].id : 0;
            var currentCompany = this.available_branches[0] || {};
            this.company_name = currentCompany.name || _t('Current Branch');
            this.company_image_url = this.branch_id ?
                '/web/image?model=res.company&id=' + this.branch_id + '&field=logo_web' : false;
        },

        willStart: async function () {
            await this._super(...arguments);
        },

        start: function () {
            var self = this;
            return this._super.apply(this, arguments).then(function () {
                self.$('.o_fitness_member_number').focus();
                self._renderBranchOptions();
            });
        },

        _renderBranchOptions: function() {
            var $branchContainer = this.$('.o_fitness_branch_options');
            if (!$branchContainer.length) return;

            $branchContainer.empty();

            if (!this.available_branches.length) {
                $('<div class="alert alert-warning">').text('No current branch is available.').appendTo($branchContainer);
                return;
            }

            var $row = $('<div class="row">').appendTo($branchContainer);
            
            this.available_branches.forEach(function(branch) {
                var $col = $('<div class="col-md-4 mb-3">').appendTo($row);
                var $card = $('<div class="card h-100">').appendTo($col);
                
                if (branch.is_current) {
                    $card.addClass('border-primary');
                }
                
                var $cardBody = $('<div class="card-body text-center">').appendTo($card);
                $('<h5 class="card-title">').text(branch.name).appendTo($cardBody);
                if (branch.code) {
                    $('<p class="card-text text-muted">').text('Code: ' + branch.code).appendTo($cardBody);
                }
                
                var $btn = $('<button class="btn btn-outline-primary o_fitness_branch_monitor" data-branch-id="' + branch.id + '">')
                    .text('Monitor ' + branch.name)
                    .appendTo($cardBody);
            });
        },

        _onClickBack: function() {
            this.do_action({
                type: 'ir.actions.client',
                tag: 'fitness_monitor_main_menu',
                clear_breadcrumbs: true
            });
        },

        _onStartBranchMonitor: function(ev) {
            var branchId = parseInt($(ev.currentTarget).data('branch-id'), 10);
            var branch = this.available_branches.find(function(b) { return b.id === branchId; });
            
            if (!branch) {
                this.displayNotification({
                    title: _t('Error'),
                    message: _t('Branch not found'),
                    type: 'danger'
                });
                return;
            }

            if (branchId !== this.branch_id) {
                this._prepareBranchDashboardRoute(branch);
                var companyIds = this.active_company_ids.slice();
                if (companyIds.indexOf(branchId) === -1) {
                    companyIds.push(branchId);
                }
                session.setCompanies(branchId, companyIds);
                return;
            }

            this._openBranchMonitor(branch);
        },

        _prepareBranchDashboardRoute: function (branch) {
            $.bbq.pushState({
                action: 'fitness_monitor_dashboard',
                branch_id: branch.id,
                branch_name: branch.name,
                company_name: branch.name,
                company_image_url: '/web/image?model=res.company&id=' +
                    branch.id + '&field=logo_web',
                mode: 'branch',
            }, 0);
        },

        _openBranchMonitor: function (branch) {
            this.do_action({
                type: 'ir.actions.client',
                tag: 'fitness_monitor_dashboard',
                params: {
                    branch_id: branch.id,
                    branch_name: branch.name,
                    company_name: this.company_name,
                    company_image_url: this.company_image_url,
                    mode: 'branch'
                }
            });
        }
    });

    var FitnessMonitorDashboard = AbstractAction.extend({
        contentTemplate: 'FitnessMonitorDashboard',

        events: {
            'click .o_fitness_back_button': '_onClickBack',
            'click .o_reload_checkins': '_onReloadCheckins',
            'click .o_fitness_apply_filters': '_onApplyFilters',
            'click .o_monitor_allow_gym': '_onAllowGym',
            'click .o_monitor_cancel_allow_gym': '_onCancelAllowGym',
            'click .o_monitor_invoice_details': '_onViewInvoiceDetails',
            'click .o_monitor_acknowledge_alert': '_onAcknowledgeAlert',
            'click .o_monitor_alert_group': '_onOpenAlertGroup',
            'click .o_monitor_member_card': '_onOpenMemberForm',
            'keydown .o_monitor_member_card': '_onOpenMemberForm',
            'click .o_monitor_checkin_queue_toggle': '_onToggleCheckinQueue',
        },

        init: function (parent, action) {
            this._super.apply(this, arguments);
            var params = action.params || {};
            this.company_name = params.company_name || '';
            this.company_image_url = params.company_image_url || '';
            this.mode = params.mode || 'branch';
            this.branch_id = asInteger(params.branch_id || (session.user_context.allowed_company_ids || [])[0]);
            this.branch_name = params.branch_name || '';
            this.checkin_records = [];
            this.latest_checkin = false;
            this.showAllCheckins = false;
            this.recordsById = {};
            this.alertRecordsById = {};
            this.alertGroupsByCode = {};
            this.channel = 'kiosk.monitor.branch.' + this.branch_id;
            this.cursorStore = new CursorStore(window.sessionStorage, session.db, session.uid);
            this.cursor = this.cursorStore.read(this.branch_id);
            this.userTimezone = (session.user_context || {}).tz || '';
            this.filters = {};
            this.monitorPolicy = DEFAULT_MONITOR_POLICY;
            this.syncTimeout = null;
            this.countdownInterval = null;
            this.staleInterval = null;
            this.lastSuccessfulSyncAt = 0;
            this.errorCount = 0;
            this.expiryReloaded = {};
            this.busConnected = false;
            this.busServiceConnected = false;
            this.destroyed = false;
            this.syncPromise = null;
            this.syncFlight = null;
            this.syncGeneration = 0;
            this.detailHydrationsById = {};
            this.pendingInvalidationsById = {};
            this.renderFlight = null;
            this.notificationHandler = this._onBusNotification.bind(this);
            this.onlineHandler = this._onConnectivityChange.bind(this);
            this.busConnectHandler = this._onBusConnect.bind(this);
            this.busDisconnectHandler = this._onBusDisconnect.bind(this);
        },

        willStart: async function () {
            await this._super(...arguments);
            if (!this.branch_id) {
                throw new Error(_t('A current branch is required for the monitor.'));
            }
            await this._loadQueue();
            await this._syncFromCursor().catch(function () {
                // The queue is still renderable; scheduled cursor recovery continues.
            });
        },

        /**
         * @override
         */
        start: function () {
            var self = this;

            return this._super.apply(this, arguments).then(function () {
                self._renderCheckins();
                self._startLiveSync();
            });
        },

        _loadQueue: async function () {
            var response = await this._rpc({
                model: 'member.checkin',
                method: 'monitor_get_queue',
                args: [this.branch_id, this.filters, LIVE_SYNC_POLICY.queueLimit],
            });
            if (!response || !Array.isArray(response.items) ||
                    !Array.isArray(response.alert_items)) {
                throw new Error(_t('The monitor returned an invalid queue.'));
            }
            this.monitorPolicy = normalizeMonitorPolicy(response.policy);
            var self = this;
            _.each(response.items, function (item) {
                self._mergeAuthoritativeRecord(item);
            });
            this.alertRecordsById = {};
            _.each(response.alert_items, function (item) {
                self._mergeAlertRecord(item);
            });
            this._refreshLatest();
        },

        _startLiveSync: function () {
            var busService = this.env && this.env.services && this.env.services.bus_service;
            if (busService) {
                busService.addEventListener('notification', this.notificationHandler);
                busService.addEventListener('connect', this.busConnectHandler);
                busService.addEventListener('reconnect', this.busConnectHandler);
                busService.addEventListener('disconnect', this.busDisconnectHandler);
                busService.addEventListener('reconnecting', this.busDisconnectHandler);
                this.busService = busService;
                this.busServiceConnected = true;
                this.busConnected = true;
                busService.addChannel(this.channel);
            }
            window.addEventListener('online', this.onlineHandler);
            window.addEventListener('offline', this.onlineHandler);
            this._updateRealtimeIndicator(this.busConnected && navigator.onLine !== false);
            this._scheduleSync();
            this.countdownInterval = setInterval(this._updateCountdowns.bind(this), 1000);
            this.staleInterval = setInterval(this._updateStaleBanner.bind(this), 1000);
        },

        _stopLiveSync: function () {
            this.destroyed = true;
            this.syncGeneration += 1;
            this.pendingInvalidationsById = {};
            this.detailHydrationsById = {};
            this.busServiceConnected = false;
            this.busConnected = false;
            this._updateRealtimeIndicator(false);
            if (this.busService) {
                this.busService.removeEventListener('notification', this.notificationHandler);
                this.busService.removeEventListener('connect', this.busConnectHandler);
                this.busService.removeEventListener('reconnect', this.busConnectHandler);
                this.busService.removeEventListener('disconnect', this.busDisconnectHandler);
                this.busService.removeEventListener('reconnecting', this.busDisconnectHandler);
                this.busService.deleteChannel(this.channel);
            }
            window.removeEventListener('online', this.onlineHandler);
            window.removeEventListener('offline', this.onlineHandler);
            clearTimeout(this.syncTimeout);
            clearInterval(this.countdownInterval);
            clearInterval(this.staleInterval);
            this.syncTimeout = null;
            this.countdownInterval = null;
            this.staleInterval = null;
        },

        _onConnectivityChange: function () {
            clearTimeout(this.syncTimeout);
            if (navigator.onLine !== false) {
                return this._runRecoverySync();
            } else {
                this.busConnected = false;
                this._updateRealtimeIndicator(false);
                this._scheduleSync();
            }
        },

        _onBusConnect: function () {
            this.busServiceConnected = true;
            this.busConnected = true;
            this._updateRealtimeIndicator(true);
            clearTimeout(this.syncTimeout);
            return this._runRecoverySync();
        },

        _onBusDisconnect: function () {
            this.busServiceConnected = false;
            this.busConnected = false;
            this._updateRealtimeIndicator(false);
            clearTimeout(this.syncTimeout);
            this._scheduleSync();
        },

        _updateRealtimeIndicator: function(active) {
            var $indicator = this.$('.o_realtime_indicator');
            if ($indicator.length) {
                if (active) {
                    $indicator.removeClass('inactive');
                } else {
                    $indicator.addClass('inactive');
                }
            }
        },

        _getProfilePictureUrl: function(partnerId) {
            return '/web/image/res.partner/' + partnerId + '/image_1920';
        },

        _onBusNotification: function(event) {
            var self = this;
            var accepted = false;
            _.each((event && event.detail) || [], function (notification) {
                if (!notification || notification.type !== 'kiosk_monitor_checkin') {
                    return;
                }
                var payload = notification.payload;
                var current = payload && (
                    self.recordsById[asInteger(payload.checkin_id)] ||
                    self.alertRecordsById[asInteger(payload.checkin_id)]
                );
                if (!isAcceptedInvalidation(payload, self.branch_id, current) ||
                        asInteger(payload.sync_sequence) <= self.cursor) {
                    return;
                }
                var checkinId = asInteger(payload.checkin_id);
                var pending = self.pendingInvalidationsById[checkinId];
                if (!pending || isNewerRecord(pending, payload)) {
                    self.pendingInvalidationsById[checkinId] = payload;
                }
                self._drainDetailHydration(checkinId);
                accepted = true;
            });
            if (accepted) {
                this._runRecoverySync();
            }
        },

        _drainDetailHydration: function (checkinId) {
            if (this.destroyed || this.detailHydrationsById[checkinId]) {
                return this.detailHydrationsById[checkinId] || Promise.resolve();
            }
            if (!this.pendingInvalidationsById[checkinId]) {
                return Promise.resolve();
            }
            delete this.pendingInvalidationsById[checkinId];
            var self = this;
            var generation = this.syncGeneration;
            var flight = this._rpc({
                model: 'member.checkin',
                method: 'monitor_get_detail',
                args: [[checkinId]],
            }).then(function (detail) {
                if (self.destroyed || generation !== self.syncGeneration) {
                    return;
                }
                self._mergeAuthoritativeRecord(detail);
                self._scheduleAuthoritativeRender();
            }).catch(function () {
                // Cursor catch-up remains the authoritative lost-event path.
            }).finally(function () {
                if (self.detailHydrationsById[checkinId] === flight) {
                    delete self.detailHydrationsById[checkinId];
                }
                if (self.destroyed || generation !== self.syncGeneration) {
                    return;
                }
                var latest = self.pendingInvalidationsById[checkinId];
                var currentRecord = self.recordsById[checkinId];
                if (latest && (!isAcceptedInvalidation(latest, self.branch_id, currentRecord) ||
                        asInteger(latest.sync_sequence) <= self.cursor)) {
                    delete self.pendingInvalidationsById[checkinId];
                    latest = null;
                }
                if (latest) {
                    self._drainDetailHydration(checkinId);
                }
            });
            this.detailHydrationsById[checkinId] = flight;
            return flight;
        },

        _scheduleAuthoritativeRender: function () {
            var generation = this.syncGeneration;
            if (this.destroyed) {
                return Promise.resolve();
            }
            if (this.renderFlight && this.renderFlight.generation === generation) {
                return this.renderFlight.promise;
            }
            var self = this;
            var flight = {generation: generation, promise: null};
            flight.promise = Promise.resolve().then(function () {
                if (self.destroyed || generation !== self.syncGeneration) {
                    return;
                }
                self._refreshLatest();
                self._renderCheckins();
            }).finally(function () {
                if (self.renderFlight === flight) {
                    self.renderFlight = null;
                }
            });
            this.renderFlight = flight;
            return flight.promise;
        },

        _syncFromCursor: function () {
            var generation = this.syncGeneration;
            if (this.destroyed || navigator.onLine === false) {
                return Promise.resolve();
            }
            if (this.syncFlight && this.syncFlight.generation === generation) {
                return this.syncFlight.promise;
            }
            var self = this;
            var flight = {generation: generation, promise: null};
            flight.promise = (async function () {
                var hasMore = true;
                while (hasMore && !self.destroyed) {
                    var requestCursor = self.cursor;
                    var page = await self._rpc({
                        model: 'member.checkin',
                        method: 'monitor_sync',
                        args: [
                            self.branch_id,
                            requestCursor,
                            (self.monitorPolicy || DEFAULT_MONITOR_POLICY).pageSize,
                        ],
                    });
                    if (self.destroyed || generation !== self.syncGeneration) {
                        return;
                    }
                    var validPage = validateSyncPage(page, requestCursor, self.branch_id);
                    var fullyMerged = _.every(validPage.items, function (item) {
                        return self._mergeAuthoritativeRecord(item);
                    });
                    if (!fullyMerged) {
                        throw new Error(_t('The monitor synchronization page could not be merged.'));
                    }
                    self.cursor = validPage.nextSequence;
                    self.cursorStore.write(self.branch_id, self.cursor);
                    hasMore = validPage.hasMore;
                }
                self.lastSuccessfulSyncAt = Date.now();
                self.errorCount = 0;
                self.busConnected = self.busServiceConnected === true &&
                    navigator.onLine !== false;
                self._updateRealtimeIndicator(self.busConnected);
                self._updateStaleBanner();
                self._refreshLatest();
                self._renderCheckins();
            })().catch(function (error) {
                if (self.destroyed || generation !== self.syncGeneration) {
                    return;
                }
                self.errorCount += 1;
                self.busConnected = false;
                self._updateRealtimeIndicator(false);
                self._updateStaleBanner();
                throw error;
            }).finally(function () {
                if (self.syncFlight === flight) {
                    self.syncFlight = null;
                    self.syncPromise = null;
                }
                if (!self.destroyed && generation === self.syncGeneration) {
                    self._scheduleSync();
                }
            });
            this.syncFlight = flight;
            this.syncPromise = flight.promise;
            return flight.promise;
        },

        _runRecoverySync: function () {
            var promise = this._syncFromCursor();
            if (!promise || typeof promise.catch !== 'function') {
                return Promise.resolve();
            }
            return promise.catch(function () {
                // Expected transient failures are reflected by stale/connectivity state.
            });
        },

        _scheduleSync: function () {
            if (this.destroyed) {
                return;
            }
            clearTimeout(this.syncTimeout);
            var connected = this.busConnected && navigator.onLine !== false;
            var min = connected ? LIVE_SYNC_POLICY.connectedMinMs : LIVE_SYNC_POLICY.disconnectedMinMs;
            var max = connected ? LIVE_SYNC_POLICY.connectedMaxMs : LIVE_SYNC_POLICY.disconnectedMaxMs;
            var delay = min + Math.floor(Math.random() * (max - min + 1));
            if (this.errorCount) {
                delay = Math.min(delay * Math.pow(2, this.errorCount), LIVE_SYNC_POLICY.maxErrorBackoffMs);
            }
            this.syncTimeout = setTimeout(this._runRecoverySync.bind(this), delay);
        },

        _mergeAuthoritativeRecord: function (record) {
            var id = asInteger(record && record.checkin_id);
            if (!id || asInteger(record.branch_id) !== this.branch_id) {
                return false;
            }
            var current = this.recordsById[id];
            if (current && !isNewerRecord(current, record)) {
                return true;
            }
            this._mergeAlertRecord(record);
            if (!this._matchesFilters(record)) {
                delete this.recordsById[id];
                return true;
            }
            this.recordsById[id] = record;
            return true;
        },

        _hasUnacknowledgedAlerts: function (record) {
            return _.some(record && record.alerts || [], function (alert) {
                return alert.acknowledged !== true;
            });
        },

        _isWithinActiveWindow: function (record) {
            var policy = this.monitorPolicy || DEFAULT_MONITOR_POLICY;
            var cutoff = moment.utc().subtract(policy.activeHours, 'hours');
            var checkinTime = moment.utc(record && record.checkin_time);
            return checkinTime.isValid() && !checkinTime.isBefore(cutoff);
        },

        _isWithinAlertSummaryWindow: function (record) {
            var cutoff = moment.utc().subtract(ALERT_SUMMARY_WINDOW_HOURS, 'hours');
            var checkinTime = moment.utc(record && record.checkin_time);
            return checkinTime.isValid() && !checkinTime.isBefore(cutoff);
        },

        _mergeAlertRecord: function (record) {
            var id = asInteger(record && record.checkin_id);
            if (!id || asInteger(record.branch_id) !== this.branch_id) {
                return false;
            }
            var current = this.alertRecordsById[id];
            if (current && !isNewerRecord(current, record)) {
                return true;
            }
            if (!this._isWithinAlertSummaryWindow(record) ||
                    !this._hasUnacknowledgedAlerts(record)) {
                delete this.alertRecordsById[id];
                return true;
            }
            this.alertRecordsById[id] = record;
            return true;
        },

        _matchesFilters: function (record) {
            if (!this._isWithinActiveWindow(record)) {
                return false;
            }
            if (this.filters.state && record.state !== this.filters.state) {
                return false;
            }
            if (this.filters.result_code && record.result_code !== this.filters.result_code) {
                return false;
            }
            return !this.filters.alert_code || _.some(record.alerts || [], function (alert) {
                return alert.code === this.filters.alert_code;
            }, this);
        },

        _refreshLatest: function () {
            Object.keys(this.recordsById).forEach(function (id) {
                if (!this._matchesFilters(this.recordsById[id])) {
                    delete this.recordsById[id];
                }
            }, this);
            Object.keys(this.alertRecordsById).forEach(function (id) {
                var record = this.alertRecordsById[id];
                if (!this._isWithinAlertSummaryWindow(record) ||
                        !this._hasUnacknowledgedAlerts(record)) {
                    delete this.alertRecordsById[id];
                }
            }, this);
            var records = Object.keys(this.recordsById).map(function (id) {
                return this.recordsById[id];
            }, this);
            records.sort(function (left, right) {
                var leftView = buildPresentation(left, Date.now());
                var rightView = buildPresentation(right, Date.now());
                var leftActive = leftView.showAllowGym || leftView.isWaiting ? 1 : 0;
                var rightActive = rightView.showAllowGym || rightView.isWaiting ? 1 : 0;
                return rightActive - leftActive ||
                    asInteger(right.sync_sequence) - asInteger(left.sync_sequence) ||
                    asInteger(right.checkin_id) - asInteger(left.checkin_id);
            });
            this.checkin_records = records.slice(0, LIVE_SYNC_POLICY.queueLimit);
            this.latest_checkin = records.slice().sort(function (left, right) {
                return asInteger(right.sync_sequence) - asInteger(left.sync_sequence);
            })[0] || false;
        },

        _renderCheckins: function() {
            this._renderLatestCheckin();
            this._renderBranchSummary();
            this._renderAlerts();
            this._renderRecentCheckins(this.checkin_records || []);
            this._updateCountdowns();
            this._updateStaleBanner();
        },

        _renderBranchSummary: function () {
            var $container = this.$('.o_monitor_branch_summary').empty();
            var counts = {total: 0, success: 0, warning: 0, blocked: 0};
            _.each(this.checkin_records || [], function (record) {
                var view = buildPresentation(record, Date.now());
                counts.total += 1;
                if (view.status === 'success' || record.result_code === 'GYM_CHECKIN_SUCCESS') {
                    counts.success += 1;
                } else {
                    counts.warning += 1;
                }
                if (record.state === 'blocked') { counts.blocked += 1; }
            });
            var $card = $('<section class="o_monitor_summary_card">').appendTo($container);
            var $heading = $('<div class="o_monitor_summary_heading">').appendTo($card);
            $('<h3>').text('Branch Summary').appendTo($heading);
            $('<select>').attr('aria-label', 'Summary period')
                .append($('<option>').text('Today'))
                .appendTo($heading);
            var $stats = $('<div class="o_monitor_summary_stats">').appendTo($card);
            _.each([
                ['Total check-ins', counts.total, null],
                ['Success', counts.success, formatSummaryPercent(counts.success, counts.total)],
                ['Warnings', counts.warning, formatSummaryPercent(counts.warning, counts.total)],
                ['Blocked', counts.blocked, formatSummaryPercent(counts.blocked, counts.total)]
            ], function (stat) {
                var $stat = $('<div>').appendTo($stats);
                $('<small>').text(stat[0]).appendTo($stat);
                $('<strong>').text(stat[1]).appendTo($stat);
                if (stat[2] !== null && stat[2] !== undefined) {
                    $('<span class="o_monitor_summary_percent">').text(stat[2].toFixed(1) + '%').appendTo($stat);
                }
            });
            this.$('.o_monitor_live_time').text(moment().format('h:mm A'));
            this.$('.o_monitor_business_date').text(moment().format('DD MMM YYYY'));
        },

        _showMonitorToast: function (message) {
            var $toast = this.$('.o_monitor_toast');
            if (!$toast.length) {
                return;
            }
            window.clearTimeout(this.monitorToastTimer);
            $toast.text(message).addClass('is-visible');
            this.monitorToastTimer = window.setTimeout(function () {
                $toast.removeClass('is-visible');
            }, 1800);
        },

        _formatDisplayTime: function(value) {
            if (!value) {
                return '-';
            }
            var parsed = moment.utc(value);
            if (parsed.isValid()) {
                if (this.userTimezone && typeof parsed.tz === 'function') {
                    parsed = parsed.tz(this.userTimezone);
                } else {
                    parsed = parsed.local();
                }
            }
            return parsed.isValid() ? parsed.format('DD MMM YYYY, h:mm A') : value;
        },

        _formatDisplayDate: function(value) {
            if (!value) {
                return 'No active package';
            }
            var parsed = moment.utc(value);
            return parsed.isValid() ? parsed.format('DD MMM YYYY') : value;
        },

        _getRecordImageUrl: function(record) {
            return this._getProfilePictureUrl(record && record.member_id);
        },

        _enableMemberNavigation: function($card, record) {
            if (!record || !asInteger(record.member_id)) {
                return;
            }
            $card.addClass('o_monitor_member_card')
                .attr('data-member-id', record.member_id)
                .attr('role', 'button')
                .attr('tabindex', '0')
                .attr('aria-label', 'Open ' + (record.member_name || 'member') + ' membership');
        },

        _renderLatestCheckin: function() {
            var $container = this.$('.o_kiosk_monitor_latest');
            var record = this.latest_checkin;
            $container.empty();

            if (!record) {
                $container.append(
                    $('<div class="o_kiosk_monitor_empty">')
                        .append($('<div class="o_kiosk_monitor_empty_icon"><i class="fa fa-qrcode"/></div>'))
                        .append($('<h2>').text('Waiting for member check-in'))
                        .append($('<p>').text('The next kiosk scan will appear here automatically.'))
                );
                return;
            }

            var view = buildPresentation(record, Date.now());
            var nextActivity = record.next_activity || false;
            var $card = $('<div class="o_kiosk_monitor_latest_card o_fitness_new_checkin">')
                .attr('data-checkin-id', record.checkin_id)
                .addClass(view.isR1 ? 'o_monitor_r1' : '')
                .addClass(view.isWaiting ? 'o_monitor_waiting' : '')
                .addClass(view.isSuccess ? 'o_monitor_success' : '')
                .appendTo($container);
            $('<span class="o_monitor_status_ribbon">')
                .addClass('o_monitor_status_ribbon_' + view.status)
                .text(view.ribbonText)
                .appendTo($card);
            this._enableMemberNavigation($card, record);
            var $profile = $('<div class="o_kiosk_monitor_profile">').appendTo($card);
            appendAvatar($profile, record, 'o_kiosk_monitor_avatar');

            var $info = $('<div class="o_kiosk_monitor_latest_info">').appendTo($card);
            $('<div class="o_kiosk_monitor_label">').text('Latest Check-In').appendTo($info);
            var $memberBody = $('<div class="o_monitor_member_body o_monitor_member_detail_actions">').appendTo($info);
            var $identityDetails = $('<div class="o_monitor_member_identity_details o_monitor_member_details">').appendTo($memberBody);
            $('<h1>').text(record.member_name || 'Unknown Member').appendTo($identityDetails);
            this._appendStateBadges($identityDetails, record, view);
            $('<div class="o_kiosk_monitor_activity">').text(
                nextActivity ? nextActivity.name :
                    (record.checkin_type === 'gym' ? 'Gym Access' : 'Check-In')
            ).appendTo($identityDetails);

            var $embeddedActions = $('<section class="o_monitor_embedded_actions">').appendTo($memberBody);
            $('<h3>').text('Front Desk Actions').appendTo($embeddedActions);
            var $actionArea = this._appendActionArea($embeddedActions, record, view);
            if (!$actionArea.children().length) {
                $embeddedActions.remove();
            }
            var $meta = $('<div class="o_kiosk_monitor_meta_grid">').appendTo($memberBody);
            this._appendMeta($meta, 'Home Branch', record.branch_name || this.branch_name || '-', 'map-marker');
            this._appendMeta($meta, 'Scan Time', this._formatDisplayTime(record.checkin_time), 'clock-o');
            this._appendMeta($meta, 'Next activity', nextActivity ? (nextActivity.name || getActivityTypeLabel(nextActivity)) : 'No scheduled activity', 'user-o');
            this._appendMeta($meta, 'Activity start', nextActivity && nextActivity.start_at ? this._formatDisplayTime(nextActivity.start_at) : 'Not scheduled', 'cube');
            this._appendMeta($meta, 'Next Package Expiry', this._formatDisplayDate(record.next_package_expiry), 'calendar');
            this._appendMeta($meta, 'Status', view.statusText, 'credit-card');
            var unresolvedAlerts = _.filter(record.alerts || [], function (alert) {
                return !alert.acknowledged;
            });
            if (unresolvedAlerts.length) {
                var $latestAlerts = $('<section class="o_monitor_latest_alerts">').appendTo($card);
                var $latestAlertList = $('<div class="o_monitor_latest_alert_list">').appendTo($latestAlerts);
                _.each(unresolvedAlerts, function (alert) {
                    if (alert.code === 'O1' && record.can_view_financial_details === true) {
                        var safeDetails = alert.safe_details || {};
                        var invoiceSummary = safeDetails.invoice_count === 1 ? '1 live unpaid invoice' :
                            safeDetails.invoice_count > 1 ? safeDetails.invoice_count + ' live unpaid invoices' :
                                (safeDetails.has_overdue ? 'Overdue invoices require review.' : 'Member has unpaid invoices.');
                        $('<button class="o_monitor_latest_invoice_alert o_monitor_invoice_details">')
                            .attr('data-checkin-id', record.checkin_id)
                            .append(prototypeIcon('file'))
                            .append($('<div>').append($('<strong>').text('Outstanding Invoices')).append($('<small>').text(invoiceSummary)))
                            .append($('<strong class="o_monitor_latest_invoice_summary">').text(safeDetails.has_overdue ? 'Overdue present' : 'Open detail'))
                            .append(prototypeIcon('chevron-right'))
                            .appendTo($latestAlertList);
                        return;
                    }
                    $('<div class="o_monitor_latest_alert">')
                        .addClass(alert.severity === 'red' ? 'o_monitor_alert_red' : 'o_monitor_alert_orange')
                        .append(prototypeIcon(alertIconName(alert)))
                        .append($('<div>').append($('<strong>').text(getAlertTitle(alert))).append($('<small>').text(alert.staff_message || 'Please review this check-in.')))
                        .append(prototypeIcon('chevron-right'))
                        .appendTo($latestAlertList);
                });
            }
        },

        _appendStateBadges: function ($container, record, view) {
            var $badges = $('<div class="o_monitor_badges">').appendTo($container);
            $('<span class="o_monitor_status_badge">')
                .addClass(view.isR1 && !view.isSuccess ? 'o_monitor_badge_red' : '')
                .addClass(view.isWaiting ? 'o_monitor_badge_waiting' : '')
                .addClass(view.isSuccess ? 'o_monitor_badge_success' : '')
                .text(view.statusText)
                .appendTo($badges);
            _.each(record.alerts || [], function (alert) {
                if (!HIDDEN_ALERT_BADGES[alert.code] &&
                        (alert.severity === 'orange' || alert.code.charAt(0) === 'O')) {
                    $('<span class="o_monitor_alert_badge">')
                        .text(getAlertTitle(alert))
                        .appendTo($badges);
                }
            });
            if (view.auditText) {
                $('<span class="o_monitor_audit_badge">').text(view.auditText).appendTo($badges);
            }
        },

        _appendActionArea: function ($container, record, view) {
            var $actions = $('<div class="o_monitor_action_area">').appendTo($container);
            if (view.showAllowGym) {
                $('<button class="btn btn-danger o_monitor_allow_gym">')
                    .attr('data-checkin-id', record.checkin_id)
                    .append(prototypeIcon('run'))
                    .append($('<span>').append($('<b>').text('Allow Gym Check-In')).append($('<small>').text('Convert to gym usage')))
                    .appendTo($actions);
            } else if (view.showIneligible) {
                $('<div class="o_monitor_ineligible">').text('No gym package is eligible for this branch.').appendTo($actions);
            } else if (view.isR1) {
                $('<button class="btn btn-danger o_monitor_allow_gym" disabled="disabled">')
                    .append(prototypeIcon('run'))
                    .append($('<span>').append($('<b>').text('Allow Gym Check-In')).append($('<small>').text('Convert to gym usage')))
                    .appendTo($actions);
            } else if (view.isWaiting) {
                $('<strong>').text('Waiting for member to rescan').appendTo($actions);
                $('<span class="o_monitor_countdown">')
                    .attr('data-expires-at', record.allow_gym_expires_at)
                    .appendTo($actions);
                if (view.showCancel) {
                    $('<button class="btn btn-outline-secondary o_monitor_cancel_allow_gym">')
                        .attr('data-checkin-id', record.checkin_id)
                        .text('Cancel')
                        .appendTo($actions);
                }
            }
            if (view.isR1 && !view.isWaiting) {
                $('<div class="o_monitor_not_attending">')
                    .append(prototypeIcon('x'))
                    .append($('<span>').append($('<b>').text('Not Attending')).append($('<small>').text('No cancellation action is configured for this check-in.')))
                    .appendTo($actions);
            }
            return $actions;
        },

        _appendMeta: function($container, label, value, icon) {
            $('<div class="o_kiosk_monitor_meta_item">')
                .append(icon ? prototypeIcon(icon) : '')
                .append($('<span>').text(label))
                .append($('<strong>').text(value || '-'))
                .appendTo($container);
        },

        _renderAlerts: function() {
            var $container = this.$('.o_kiosk_monitor_alerts');
            var records = Object.keys(this.alertRecordsById).map(function (id) {
                return this.alertRecordsById[id];
            }, this).filter(function (record) {
                return this._isWithinAlertSummaryWindow(record) &&
                    this._hasUnacknowledgedAlerts(record);
            }, this).sort(function (left, right) {
                return moment.utc(right.checkin_time).valueOf() -
                    moment.utc(left.checkin_time).valueOf() ||
                    asInteger(right.checkin_id) - asInteger(left.checkin_id);
            });
            $container.empty();
            var groups = this._groupAlertRecords(records);
            this.alertGroupsByCode = {};
            _.each(groups, function (group) {
                this.alertGroupsByCode[group.code] = group;
            }.bind(this));

            if (!groups.length) {
                return;
            }

            var $card = $('<section class="o_monitor_member_alerts_panel">').appendTo($container);
            var $header = $('<div class="o_monitor_member_alerts_header">').appendTo($card);
            $('<h3>').text('Member Alerts').appendTo($header);
            $('<span>').text('Last 24 hours').appendTo($header);

            var $alertCards = $('<div class="o_monitor_alert_cards">').appendTo($card);
            _.each(groups, function(group) {
                var memberCount = Object.keys(group.memberIds).length;
                var memberLabel = memberCount + (memberCount === 1 ? ' member' : ' members');
                var $alert = $('<button type="button" class="o_monitor_alert_card o_monitor_member_alert_row o_monitor_alert_group">')
                    .addClass(group.severity === 'red' ? 'o_monitor_alert_red' : 'o_monitor_alert_orange')
                    .attr('data-alert-code', group.code)
                    .appendTo($alertCards);
                prototypeIcon(alertIconName(group.alert), 'o_monitor_member_alert_icon').appendTo($alert);
                var $copy = $('<div class="o_monitor_member_alert_copy">').appendTo($alert);
                $('<strong>').text(group.title).appendTo($copy);
                $('<p>').text(memberLabel).appendTo($copy);
                prototypeIcon('chevron-right', 'o_monitor_member_alert_chevron').appendTo($alert);
            });
        },

        _groupAlertRecords: function (records) {
            var groupsByCode = {};
            _.each(records, function (record) {
                _.each(record.alerts || [], function (alert) {
                    if (alert.acknowledged === true) {
                        return;
                    }
                    var code = alert.code || 'unknown';
                    var group = groupsByCode[code];
                    if (!group) {
                        group = {
                            code: code,
                            title: getAlertTitle(alert),
                            severity: alert.severity,
                            alert: alert,
                            entries: [],
                            memberIds: {},
                        };
                        groupsByCode[code] = group;
                    }
                    group.entries.push({record: record, alert: alert});
                    var memberKey = asInteger(record.member_id) ||
                        ('checkin-' + asInteger(record.checkin_id));
                    group.memberIds[memberKey] = true;
                    if (alert.severity === 'red') {
                        group.severity = 'red';
                    }
                });
            });
            return Object.keys(groupsByCode).map(function (code) {
                return groupsByCode[code];
            }).sort(function (left, right) {
                if (left.severity !== right.severity) {
                    return left.severity === 'red' ? -1 : 1;
                }
                return left.title.localeCompare(right.title);
            });
        },

        _renderRecentCheckins: function(records) {
            var $container = this.$('.o_kiosk_monitor_recent');
            $container.empty();

            if (!records.length) {
                var activeHours = (this.monitorPolicy || DEFAULT_MONITOR_POLICY).activeHours;
                $('<div class="o_kiosk_monitor_recent_empty">')
                    .text('No check-ins in the last ' + activeHours + ' hours.')
                    .appendTo($container);
                return;
            }

            var visibleRecords = records.slice(0, 6);
            _.each(visibleRecords, function(record) {
                var view = buildPresentation(record, Date.now());
                var $item = $('<div class="o_kiosk_monitor_recent_item">')
                    .attr('data-checkin-id', record.checkin_id)
                    .addClass('o_monitor_' + view.status)
                    .addClass(view.isR1 ? 'o_monitor_r1' : '')
                    .addClass(view.isWaiting ? 'o_monitor_waiting' : '')
                    .addClass(view.isSuccess ? 'o_monitor_success' : '')
                    .appendTo($container);
                this._enableMemberNavigation($item, record);
                $('<span class="o_monitor_queue_ribbon">').addClass('o_monitor_queue_' + view.status).text(view.ribbonText).appendTo($item);
                appendAvatar($item, record, 'o_monitor_queue_avatar');
                var $body = $('<div class="o_monitor_recent_body">').appendTo($item);
                $('<strong>').text(record.member_name || 'Unknown Member').appendTo($body);
                $('<span>').text(moment.utc(record.checkin_time).local().format('h:mm A')).appendTo($body);
                prototypeIcon('chevron-right', 'o_monitor_queue_chevron').appendTo($item);
            }.bind(this));
        },

        _openCheckinHistory: function() {
            var $content = $('<div class="o_monitor_checkin_history"/>');
            _.each(this.checkin_records || [], function(record) {
                var $item = $('<div class="o_kiosk_monitor_recent_item">').appendTo($content);
                this._enableMemberNavigation($item, record);
                appendAvatar($item, record, 'o_monitor_queue_avatar');
                $('<div class="o_monitor_recent_body">').append($('<strong>').text(record.member_name || 'Unknown Member')).append($('<span>').text(this._formatDisplayTime(record.checkin_time))).appendTo($item);
            }.bind(this));
            new Dialog(this, {title: _t('Check-in history'), $content: $content, buttons: [{text: _t('Close'), close: true}]}).open();
        },

        _onOpenMemberForm: function(event) {
            if (event.type === 'keydown' && event.key !== 'Enter' && event.key !== ' ') {
                return;
            }
            if ($(event.target).closest(
                '.o_monitor_action_area, .o_monitor_alert_card_actions, ' +
                '.o_monitor_alert_group_member_actions'
            ).length) {
                return;
            }
            var memberId = asInteger($(event.currentTarget).data('member-id'));
            if (!memberId) {
                return;
            }
            event.preventDefault();
            this.do_action({
                type: 'ir.actions.act_window',
                res_model: 'res.partner',
                res_id: memberId,
                views: [[false, 'form']],
                target: 'current',
            });
        },

        _onToggleCheckinQueue: function() {
            this._openCheckinHistory();
            this._showMonitorToast(_t('Showing all check-ins'));
        },

        _onClickBack: function() {
            this._stopLiveSync();
            this.do_action({
                type: 'ir.actions.client',
                tag: 'fitness_monitor_mode',
                clear_breadcrumbs: true
            });
        },

        _onReloadCheckins: async function () {
            this.syncGeneration += 1;
            this.showAllCheckins = false;
            this.cursorStore.clear(this.branch_id);
            this.cursor = 0;
            this.recordsById = {};
            this.alertRecordsById = {};
            this.alertGroupsByCode = {};
            this.pendingInvalidationsById = {};
            this.detailHydrationsById = {};
            await this._loadQueue();
            await this._syncFromCursor();
            this._showMonitorToast(_t('Monitor refreshed'));
        },

        _onApplyFilters: async function () {
            this.filters = {};
            var state = this.$('.o_monitor_filter_state').val();
            var resultCode = this.$('.o_monitor_filter_result').val();
            var alertCode = this.$('.o_monitor_filter_alert').val();
            if (state) { this.filters.state = state; }
            if (resultCode) { this.filters.result_code = resultCode; }
            if (alertCode) { this.filters.alert_code = alertCode; }
            this.recordsById = {};
            await this._loadQueue();
            this._renderCheckins();
        },

        _recordFromEvent: function (event) {
            var checkinId = asInteger($(event.currentTarget).data('checkin-id'));
            return this.recordsById[checkinId] || this.alertRecordsById[checkinId];
        },

        _reloadAuthoritativeRecord: async function (checkinId) {
            var detail = await this._rpc({
                model: 'member.checkin',
                method: 'monitor_get_detail',
                args: [[checkinId]],
            });
            if (!this.destroyed) {
                this._mergeAuthoritativeRecord(detail);
                this._refreshLatest();
                this._renderCheckins();
            }
            return detail;
        },

        _runVersionedAction: async function (event, method) {
            var record = this._recordFromEvent(event);
            if (!record) { return; }
            $(event.currentTarget).prop('disabled', true);
            try {
                var detail = await this._rpc({
                    model: 'member.checkin',
                    method: method,
                    args: [[record.checkin_id], record.version],
                });
                this._mergeAuthoritativeRecord(detail);
                this._refreshLatest();
                this._renderCheckins();
            } catch (error) {
                await this._reloadAuthoritativeRecord(record.checkin_id);
                var errorMessage = (error && error.data && error.data.message) ||
                    (error && error.message) || '';
                var conflict = /changed|refresh/i.test(errorMessage);
                this.displayNotification({
                    title: conflict ? _t('Check-in changed') : _t('Action not completed'),
                    message: conflict ?
                        _t('The latest state has been loaded. Review it and try again.') :
                        _t('This action is not available. The latest check-in state has been loaded.'),
                    type: conflict ? 'warning' : 'danger',
                });
            }
        },

        _onAllowGym: function (event) {
            return this._runVersionedAction(event, 'action_allow_gym');
        },

        _onCancelAllowGym: function (event) {
            return this._runVersionedAction(event, 'action_cancel_allow_gym');
        },

        _onAcknowledgeAlert: async function (event) {
            var record = this._recordFromEvent(event);
            if (!record) { return; }
            var checkinId = asInteger(record.checkin_id);
            var alertId = asInteger($(event.currentTarget).data('alert-id'));
            try {
                var detail = await this._rpc({
                    model: 'member.checkin',
                    method: 'action_acknowledge_alert',
                    args: [[checkinId], alertId],
                });
                if (this.destroyed) {
                    return;
                }
                this._mergeAuthoritativeRecord(detail);
                this._refreshLatest();
                this._renderCheckins();
            } catch (error) {
                this.displayNotification({
                    title: _t('Alert not acknowledged'),
                    message: _t('The alert is still active. Please try again.'),
                    type: 'warning',
                });
            }
        },

        _onOpenAlertGroup: function (event) {
            event.preventDefault();
            event.stopPropagation();
            var code = String($(event.currentTarget).data('alert-code') || '');
            var group = this.alertGroupsByCode[code];
            if (!group) {
                return;
            }
            var memberCount = Object.keys(group.memberIds).length;
            var memberLabel = memberCount + (memberCount === 1 ? ' member' : ' members');
            var $content = $('<div class="o_monitor_alert_group_members">');
            _.each(group.entries, function (entry) {
                var record = entry.record;
                var alert = entry.alert;
                var $member = $('<article class="o_monitor_alert_group_member">')
                    .attr('data-checkin-id', record.checkin_id)
                    .appendTo($content);
                this._enableMemberNavigation($member, record);
                appendAvatar($member, record, 'o_monitor_alert_group_avatar');
                var $copy = $('<div class="o_monitor_alert_group_member_copy">').appendTo($member);
                $('<strong>').text(record.member_name || 'Unknown Member').appendTo($copy);
                $('<span>').text(this._formatDisplayTime(record.checkin_time)).appendTo($copy);
                $('<p>').text(alert.staff_message || 'Please review this member.').appendTo($copy);
                var $actions = $('<div class="o_monitor_alert_group_member_actions">').appendTo($member);
                $('<button class="btn btn-sm btn-outline-secondary o_monitor_acknowledge_alert">')
                    .attr('data-checkin-id', record.checkin_id)
                    .attr('data-alert-id', alert.id)
                    .text('Acknowledge')
                    .appendTo($actions);
                if (alert.code === 'O1' && record.can_view_financial_details === true) {
                    $('<button class="btn btn-sm btn-outline-primary o_monitor_invoice_details">')
                        .attr('data-checkin-id', record.checkin_id)
                        .text('View overdue invoices')
                        .appendTo($actions);
                }
            }.bind(this));
            var dialog = new Dialog(this, {
                title: group.title + ' — ' + memberLabel,
                $content: $content,
                buttons: [{text: _t('Close'), close: true}],
            });
            $content.on('click', '.o_monitor_acknowledge_alert', async function (clickEvent) {
                await this._onAcknowledgeAlert(clickEvent);
                dialog.close();
            }.bind(this));
            $content.on('click', '.o_monitor_invoice_details',
                this._onViewInvoiceDetails.bind(this));
            $content.on('click keydown', '.o_monitor_alert_group_member',
                this._onOpenMemberForm.bind(this));
            dialog.open();
        },

        _onViewInvoiceDetails: async function (event) {
            var record = this._recordFromEvent(event);
            if (!record || record.can_view_financial_details !== true) { return; }
            var checkinId = asInteger(record.checkin_id);
            try {
                var invoices = await this._rpc({
                    model: 'member.checkin',
                    method: 'monitor_get_unpaid_invoice_details',
                    args: [[checkinId]],
                });
                var currentRecord = this.recordsById[checkinId] ||
                    this.alertRecordsById[checkinId];
                if (this.destroyed || !currentRecord ||
                        currentRecord.can_view_financial_details !== true) {
                    return;
                }
                var $table = buildInvoiceTable(invoices);
                new Dialog(this, {
                    title: _t('Unpaid invoice details'),
                    $content: $table,
                    buttons: [{text: _t('Close'), close: true}],
                }).open();
            } catch (error) {
                this.displayNotification({
                    title: _t('Invoice details unavailable'),
                    message: _t('Financial details could not be loaded. The alert remains active.'),
                    type: 'warning',
                });
            }
        },

        _updateCountdowns: function () {
            var self = this;
            var expiredIds = {};
            this.$('.o_monitor_countdown').each(function () {
                var expiry = moment.utc($(this).data('expires-at'));
                var seconds = expiry.isValid() ? Math.max(0, Math.ceil((expiry.valueOf() - Date.now()) / 1000)) : 0;
                var minutes = Math.floor(seconds / 60);
                var remainder = String(seconds % 60).padStart(2, '0');
                $(this).text(seconds ? 'Expires in ' + minutes + ':' + remainder : 'Permission expired; refreshing…');
                if (!seconds) {
                    var $actions = $(this).closest('.o_monitor_action_area');
                    $actions.find('strong').text('Allow Gym permission expired');
                    $actions.find('.o_monitor_cancel_allow_gym').prop('disabled', true);
                    var checkinId = asInteger($actions.closest('[data-checkin-id]').data('checkin-id'));
                    if (checkinId && !self.expiryReloaded[checkinId]) {
                        self.expiryReloaded[checkinId] = true;
                        expiredIds[checkinId] = true;
                    }
                }
            });
            _.each(Object.keys(expiredIds), function (checkinId) {
                self._reloadAuthoritativeRecord(asInteger(checkinId)).catch(function () {
                    self._renderCheckins();
                });
            });
        },

        _updateStaleBanner: function () {
            var stale = !this.lastSuccessfulSyncAt ||
                Date.now() - this.lastSuccessfulSyncAt > LIVE_SYNC_POLICY.staleAfterMs;
            this.$('.o_monitor_stale_banner').toggleClass('d-none', !stale);
        },

        destroy: function() {
            this._stopLiveSync();
            this._super.apply(this, arguments);
        }
    });

    core.action_registry.add('fitness_monitor_main_menu', FitnessMonitorMainMenu);
    core.action_registry.add('fitness_monitor_mode', FitnessMonitorMode);
    core.action_registry.add('fitness_monitor_dashboard', FitnessMonitorDashboard);

    return {
        FitnessMonitorMainMenu: FitnessMonitorMainMenu,
        FitnessMonitorMode: FitnessMonitorMode,
        FitnessMonitorDashboard: FitnessMonitorDashboard,
        LIVE_SYNC_POLICY: LIVE_SYNC_POLICY,
        normalizeMonitorPolicy: normalizeMonitorPolicy,
        CursorStore: CursorStore,
        buildMonitorBranches: buildMonitorBranches,
        buildPresentation: buildPresentation,
        isNewerRecord: isNewerRecord,
        isAcceptedInvalidation: isAcceptedInvalidation,
        validateSyncPage: validateSyncPage,
        buildInvoiceTable: buildInvoiceTable
    };
});
