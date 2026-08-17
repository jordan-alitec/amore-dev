/**
 * Fitness Main Menu Component
 * 
 * Displays the initial kiosk interface with sign-in/out functionality.
 * Shows current time and provides navigation to kiosk mode.
 * 
 * @author Alitec PTE LTD
 */

odoo.define('am_fitness_kiosk.fitness_main_menu', function (require) {
    "use strict";

    var BaseFitnessComponent = require('am_fitness_kiosk.base_fitness_component');
    var core = require('web.core');
    var session = require('web.session');
    var _t = core._t;

    var KIOSK_ERROR_MESSAGES = {
        1: 'Invalid QR Code. Please generate a valid QR code using the mobile app.',
        5: 'System error detected. Please contact the front desk for assistance.',
        7: 'QR Code is invalid or has expired. Please generate a new QR code using the mobile app.',
        13: 'Invalid QR Code. Please generate a valid QR code using the mobile app.',
        15: 'There is no valid package for entry. Please contact the front desk for assistance.',
        18: 'QR Code is invalid or has expired. Please generate a new QR code using the mobile app.',
        19: 'Please generate the QR code when you are near the kiosk.',
        20: 'Please generate the QR code when you are near the kiosk.',
        21: 'Member details could not be found. Please contact the front desk for assistance.',
        23: 'Please generate the QR code when you are near the kiosk.',
        24: 'Member details could not be found. Please contact the front desk for assistance.',
        25: 'There is no valid package for entry. Please contact the front desk for assistance.',
        26: 'System error detected. Please contact the front desk for assistance.',
        27: 'System error detected. Please contact the front desk for assistance.',
        28: 'There is no valid package for entry. Please contact the front desk for assistance.',
        29: 'System error detected. Please contact the front desk for assistance.',
        30: 'System error detected. Please contact the front desk for assistance.',
    };

    var KIOSK_ERROR_CODE_BY_TEXT = {
        'Payload does not look like encrypted token': 1,
        'Empty or invalid payload': 2,
        'Invalid kiosk QR token format': 4,
        'Redis is not configured for kiosk QR tokens': 5,
        'Failed to resolve QR token': 6,
        'QR token is invalid or has expired': 7,
        'QR token payload is corrupted': 8,
        'Invalid v2 token payload': 9,
        'Invalid v3 token payload': 10,
        'Invalid v3 payload length': 11,
        'Unsupported member prefix in v3 payload': 12,
        'Decryption failed': 13,
        'Decryption RPC error': 13,
        'Decrypted data is not a JSON object': 14,
        'QR code is not valid for this kiosk branch': 15,
        'Decrypted data missing member_id': 16,
        'Invalid exp format in decrypted data': 17,
        'QR code has expired': 18,
        'Invalid latitude/longitude in decrypted data': 19,
        'QR code location too far from kiosk': 20,
        'Member not found': 24,
        'No valid gym package available': 25,
        'Invalid kiosk session': 26,
        'Kiosk session is not valid for this branch.': 26,
        'Invalid kiosk branch': 27,
        'Invalid kiosk branch.': 27,
        'Member does not belong to this kiosk branch': 28,
        'Failed to process check-in': 29,
        'Unable to process kiosk request.': 29,
        'This kiosk operation is not allowed.': 29,
        'Scanned code is too long. Please try again.': 30,
    };

    /**
     * Main Menu Component
     * Extends BaseFitnessComponent for common functionality
     */
    var FitnessMainMenu = BaseFitnessComponent.extend({
        contentTemplate: 'FitnessMainMenu',

        events: {},

        /**
         * Initialize the main menu component
         * @param {Object} parent - Parent widget
         * @param {Object} action - Action configuration
         */
        init: function (parent, action) {
            this._super.apply(this, arguments);
            this.partner = false;
            this.company_name = false;
            this.company_branch_name = false;
            this.company_image_url = false;
            this.current_date_label = '';
            this._mainMenuClockInterval = null;
            this._scannerBuffer = '';
            this._scannerLastKeyTime = 0;
            this._scannerIdleResetMs = 500;
            this._scannerMaxPayloadLength = 512;
            this._scannerProcessing = false;
            this._documentKeyHandler = null;
        },

        /**
         * Fetch current user's partner information before rendering
         * Uses a single RPC call to get partner data
         */
        willStart: async function () {
            await this._super(...arguments);
            try {
                const partners = await this._rpc({
                    model: 'res.partner',
                    method: 'search_read',
                    domain: [['user_ids', 'in', session.uid]],
                    fields: ['id', 'name', 'avatar_128'],
                    limit: 1,
                });
                this.partner = partners.length ? partners[0] : false;

                const companyInfo = await this._rpc({
                    model: 'res.users',
                    method: 'get_current_company_info',
                    context: session.user_context,
                });

                if (companyInfo) {
                    this.company_name = companyInfo.name || '';
                    this.company_branch_name = this._formatBranchName(this.company_name);
                    this.company_image_url = companyInfo.logo_url || '/web/image?model=res.company&id=' + companyInfo.id + '&field=logo';
                }
            } catch (error) {
                console.error('Failed to fetch main menu information:', error);
                this.partner = false;
            }
        },

        /**
         * Initialize UI components after rendering
         * Sets up the clock update interval
         */
        start: function () {
            var self = this;
            return this._super.apply(this, arguments).then(function () {
                // Only set status if the element exists
                if (self.$('.o_kiosk_status').length) {
                    self._setStatus(_t('Scanner is idle. Click Start Scan.'));
                }
                self._startMainMenuClock();
                self._addDocumentEventListeners();
            });
        },

        _formatBranchName: function(companyName) {
            var name = (companyName || '').trim();
            return name.replace(/^amore\s*/i, '').trim() || name;
        },

        _startMainMenuClock: function() {
            var self = this;
            this._updateMainMenuDateTime();
            this._mainMenuClockInterval = setInterval(function() {
                self._updateMainMenuDateTime();
            }, 1000);
        },

        _updateMainMenuDateTime: function() {
            var now = new Date();
            var $time = this.$('.o_amore_main_menu_time');
            var $date = this.$('.o_amore_main_menu_date');
            var hours = String(now.getHours() % 12 || 12).padStart(2, '0');
            var minutes = String(now.getMinutes()).padStart(2, '0');
            var meridiem = now.getHours() >= 12 ? 'PM' : 'AM';

            if ($time.length) {
                $time.text(hours + '.' + minutes + meridiem);
            }
            if ($date.length) {
                $date.text(now.toLocaleDateString([], {
                    weekday: 'long',
                    month: 'long',
                    day: 'numeric',
                    year: 'numeric',
                }));
            }
        },

        destroy: function() {
            if (this._mainMenuClockInterval) {
                clearInterval(this._mainMenuClockInterval);
                this._mainMenuClockInterval = null;
            }
            this._removeDocumentEventListeners();
            this._super.apply(this, arguments);
        },

        _addDocumentEventListeners: function() {
            var self = this;
            this._removeDocumentEventListeners();
            this._documentKeyHandler = function(ev) {
                self._handleScannerKeyDown(ev);
            };
            document.addEventListener('keydown', this._documentKeyHandler, {
                passive: false,
                capture: true,
            });
        },

        _removeDocumentEventListeners: function() {
            if (this._documentKeyHandler) {
                document.removeEventListener('keydown', this._documentKeyHandler, {
                    passive: false,
                    capture: true,
                });
                this._documentKeyHandler = null;
            }
        },

        _handleScannerKeyDown: function(ev) {
            if (this._scannerProcessing) {
                return;
            }
            var key = ev.key;
            if (key === 'Enter' || key === 'Return') {
                var payload = (this._scannerBuffer || '').trim();
                this._resetScannerBuffer();
                if (payload) {
                    if (ev.cancelable) {
                        ev.preventDefault();
                    }
                    this._processHardwareScan(payload);
                }
                return;
            }

            if (!key || key.length !== 1) {
                return;
            }
            var target = ev.target || {};
            if (target.contentEditable === 'true') {
                return;
            }

            var now = Date.now();
            if (this._scannerLastKeyTime && now - this._scannerLastKeyTime > this._scannerIdleResetMs) {
                this._scannerBuffer = '';
            }
            this._scannerLastKeyTime = now;
            this._scannerBuffer += key;

            if (this._scannerBuffer.length > this._scannerMaxPayloadLength) {
                this._resetScannerBuffer();
                this._showKioskScanError('Scanned code is too long. Please try again.', 30);
            }
        },

        _resetScannerBuffer: function() {
            this._scannerBuffer = '';
            this._scannerLastKeyTime = 0;
        },

        _generateRequestId: function() {
            var cryptoApi = window.crypto;
            if (!cryptoApi) {
                return false;
            }
            if (typeof cryptoApi.randomUUID === 'function') {
                return cryptoApi.randomUUID();
            }
            if (typeof cryptoApi.getRandomValues !== 'function') {
                return false;
            }

            var bytes = new Uint8Array(16);
            cryptoApi.getRandomValues(bytes);
            bytes[6] = (bytes[6] & 0x0f) | 0x40;
            bytes[8] = (bytes[8] & 0x3f) | 0x80;
            var hex = Array.prototype.map.call(bytes, function(byte) {
                return byte.toString(16).padStart(2, '0');
            });
            return [
                hex.slice(0, 4).join(''),
                hex.slice(4, 6).join(''),
                hex.slice(6, 8).join(''),
                hex.slice(8, 10).join(''),
                hex.slice(10, 16).join(''),
            ].join('-');
        },

        _createScanAttempt: function(payload) {
            var requestId = this._generateRequestId();
            if (!requestId) {
                return false;
            }
            return {
                payload: payload,
                requestId: requestId,
            };
        },

        _isRetryableTransportError: function(error) {
            var rpcError = error && error.message;
            return Boolean(
                rpcError &&
                typeof rpcError === 'object' &&
                rpcError.code === -32098 &&
                rpcError.data &&
                /^xhr/.test(rpcError.data.type || '')
            );
        },

        _submitCheckinAttempt: function(attempt, memberNumber, latitude, longitude, retriesRemaining) {
            var self = this;
            return this._rpc({
                model: 'res.partner',
                method: 'action_check_in',
                args: [memberNumber, latitude, longitude, attempt.requestId],
            }).catch(function(error) {
                if (retriesRemaining > 0 && self._isRetryableTransportError(error)) {
                    return self._submitCheckinAttempt(
                        attempt,
                        memberNumber,
                        latitude,
                        longitude,
                        retriesRemaining - 1
                    );
                }
                throw error;
            });
        },

        _processHardwareScan: function(payload) {
            var self = this;
            if (this._scannerProcessing) {
                return false;
            }
            var attempt = this._createScanAttempt(payload);
            if (!attempt) {
                this._resetScannerBuffer();
                this._showKioskScanError('Secure request identification is unavailable.', 29);
                return false;
            }
            this._scannerProcessing = true;
            this._showVerifyingOverlay();

            return this._rpc({
                model: 'res.partner',
                method: 'kiosk_decrypt_qr_payload',
                args: [attempt.payload],
            }).then(function(result) {
                if (!result || !result.success) {
                    self._hideVerifyingOverlay();
                    self._showKioskScanError((result && result.error) || 'Payload does not look like encrypted token', 1);
                    return;
                }

                var decryptedData = result.decrypted_data || {};
                var latitude = parseFloat(decryptedData.latitude);
                var longitude = parseFloat(decryptedData.longitude);
                if (isNaN(latitude) || isNaN(longitude)) {
                    self._hideVerifyingOverlay();
                    self._showKioskScanError('Invalid latitude/longitude in decrypted data', 19);
                    return;
                }

                return self._submitCheckinAttempt(
                    attempt,
                    attempt.payload,
                    latitude,
                    longitude,
                    1
                ).then(function(checkinResult) {
                    var keys = Object.keys(checkinResult || {}).sort();
                    var isSafeResult = keys.join(',') === 'checkin_id,message,status';
                    var isPublicKiosk = Boolean(
                        window.amoreKiosk && window.amoreKiosk.registry
                    );
                    var isLegacySuccess = !isPublicKiosk &&
                        checkinResult &&
                        checkinResult.success !== false &&
                        checkinResult.result;
                    if (!isSafeResult && !isLegacySuccess) {
                        self._hideVerifyingOverlay();
                        self._showKioskScanError((checkinResult && checkinResult.error) || 'Failed to process check-in', 29);
                        return;
                    }

                    return self.do_action({
                        type: 'ir.actions.client',
                        tag: 'fitness_checkin_results',
                        params: {
                            results: isSafeResult ? checkinResult : checkinResult.result,
                            company_image_url: self.company_image_url,
                        },
                        clear_breadcrumbs: true,
                    });
                });
            }).catch(function() {
                self._hideVerifyingOverlay();
                self._showKioskScanError('Unable to process kiosk request.', 29);
            }).finally(function() {
                self._hideVerifyingOverlay();
                self._scannerProcessing = false;
                self._resetScannerBuffer();
            });
        },

        _showVerifyingOverlay: function() {
            this.$('.o_amore_verifying_overlay').removeClass('d-none');
        },

        _hideVerifyingOverlay: function() {
            this.$('.o_amore_verifying_overlay').addClass('d-none');
        },

        _showKioskScanError: function(errorText, fallbackCode) {
            this._showError(
                _t('Unable to scan QR code'),
                this._formatKioskError(errorText, fallbackCode || 1)
            );
        },

        _formatKioskError: function(errorText, fallbackCode) {
            var technicalMessage = (errorText || '').toString().trim();
            var code = KIOSK_ERROR_CODE_BY_TEXT[technicalMessage] || fallbackCode || 1;
            var publicMessage = KIOSK_ERROR_MESSAGES[code] || KIOSK_ERROR_MESSAGES[fallbackCode] || KIOSK_ERROR_MESSAGES[1];
            return publicMessage + ' [Code: ' + code + ']';
        },
    });

    return FitnessMainMenu;
});
