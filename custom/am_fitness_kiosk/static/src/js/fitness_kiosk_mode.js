/**
 * Fitness Kiosk Mode Component
 * 
 * Handles member number input and automatically processes all check-ins.
 * This component uses the streamlined auto-checkin flow with camera QR and
 * hardware scanner token support.
 * 
 * @author Alitec PTE LTD
 */

odoo.define('am_fitness_kiosk.fitness_kiosk_mode', function (require) {
    "use strict";

    var BaseFitnessComponent = require('am_fitness_kiosk.base_fitness_component');
    var QRCameraScannerMixin = require('am_fitness_kiosk.qr_camera_scanner');
    var QRScannerUtils = require('am_fitness_kiosk.qr_scanner_utils');
    var core = require('web.core');
    var session = require('web.session');
    var _t = core._t;

    var KIOSK_ERROR_MESSAGES = {
        1: 'Invalid QR Code. Please generate a valid QR code using the mobile app.',
        2: 'Invalid QR Code. Please generate a valid QR code using the mobile app.',
        3: 'Invalid QR Code. Please generate a valid QR code using the mobile app.',
        4: 'Invalid QR Code. Please generate a valid QR code using the mobile app.',
        5: 'System error detected. Please contact the front desk for assistance.',
        6: 'Invalid QR Code. Please generate a valid QR code using the mobile app.',
        7: 'QR Code is invalid or has expired. Please generate a new QR code using the mobile app.',
        8: 'Invalid QR Code. Please generate a valid QR code using the mobile app.',
        9: 'Invalid QR Code. Please generate a valid QR code using the mobile app.',
        10: 'Invalid QR Code. Please generate a valid QR code using the mobile app.',
        11: 'Invalid QR Code. Please generate a valid QR code using the mobile app.',
        12: 'Invalid QR Code. Please generate a valid QR code using the mobile app.',
        13: 'Invalid QR Code. Please generate a valid QR code using the mobile app.',
        14: 'Invalid QR Code. Please generate a valid QR code using the mobile app.',
        15: 'There is no valid package for entry. Please contact the front desk for assistance.',
        16: 'Invalid QR Code. Please generate a valid QR code using the mobile app.',
        17: 'Invalid QR Code. Please generate a valid QR code using the mobile app.',
        18: 'QR Code is invalid or has expired. Please generate a new QR code using the mobile app.',
        19: 'Please generate the QR code when you are near the kiosk.',
        20: 'Please generate the QR code when you are near the kiosk.',
        21: 'Member details could not be found. Please contact the front desk for assistance.',
        22: 'Member details could not be found. Please contact the front desk for assistance.',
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
        'No matching member was found for this code or membership number. Please try again.': 21,
        'Unable to validate member. Please try again.': 22,
        'Unable to check in without location data.': 23,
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

    // Mix the camera scanner functionality into the base component
    var FitnessKioskModeBase = BaseFitnessComponent.extend(QRCameraScannerMixin);

    /**
     * Kiosk Mode Component
     * Handles member number input and automatically processes all check-ins
     */
    var FitnessKioskMode = FitnessKioskModeBase.extend({
        contentTemplate: 'FitnessKioskMode',

        events: {
            'click .o_fitness_back_button': '_onClickBack',
            'click .o_fitness_check_in': '_onCheckIn',
            'click .o_kiosk_start_scan': '_onStartScan',
            'click .o_kiosk_stop_scan': '_onStopScan',
            'click .o_kiosk_key': '_onKeypadKey',
            'click .o_kiosk_backspace': '_onKeypadBackspace',
            'click .o_kiosk_clear': '_onKeypadClear',
            'click .o_kiosk_submit': '_onCheckIn',
            'click .o_retry_scan': '_onRetryScan',
            'keypress .o_fitness_member_number': function (e) {
                if (e.which === 13) {
                    this._onCheckIn();
                }
            },
        },

        init: function (parent, action) {
            this._super.apply(this, arguments);
            this.partner = (action.params || {}).partner || false;
            this.company_name = false;
            this.company_image_url = false;
            this.current_location = { latitude: null, longitude: null, error: null };
            // Gate to avoid multiple scans being processed in parallel
            this._qrDecodingEnabled = true;
            
            // Initialize camera scanner
            this._initCameraScanner();
            
            // Initialize hardware scanner listening. Physical scanners behave
            // like a keyboard wedge and send the QR token followed by Enter.
            this._qrScannerActive = false;
            this._qrBuffer = '';
            this._qrCaptureStartTime = 0;
            this._qrCaptureTimeout = null;
            this._qrLastKeyTime = 0;
            this._qrMinPayloadLength = 6;
            this._qrMaxPayloadLength = 512;
            this._qrScannerIdleResetMs = 500;
            
            // Add debounce mechanism for rapid scans
            this._lastScanTime = 0;
            this._scanDebounceMs = 1000; // 1 second debounce
            this._lastTouchEndAt = 0;
            this._doubleTapDelayMs = 320;
        },

        willStart: async function () {
            await this._super.apply(this, arguments);

            try {
                const companyInfo = await this._rpc({
                    model: 'res.users',
                    method: 'get_current_company_info',
                    context: session.user_context,
                });

                if (companyInfo) {
                    this.company_name = companyInfo.name;
                    this.company_image_url = companyInfo.logo_web_url || '/web/image?model=res.company&id=' + companyInfo.id + '&field=logo_web';
                }
            } catch (error) {
                console.error('Failed to fetch company information:', error);
            }
        },

        start: function () {
            var self = this;
            return this._super.apply(this, arguments).then(function () {
                // Only set status if the element exists
                if (self.$('.o_kiosk_status').length) {
                    self._setStatus(_t('Scanner is idle. Click Start Scan.'));
                }
                
                // Start listening for hardware scanner input
                self._startQrCapture();
                
                // Add document-level event listeners for hardware scanners
                self._addDocumentEventListeners();
                self._addDoubleTapCameraSwitchListener();
                
                // Auto-start camera scanner on entry if supported
                setTimeout(function(){
                    if (self.$('.o_kiosk_start_scan').length) {
                        self._onStartScan();
                    }
                }, 300);
            });
        },

        /**
         * Navigate back to main menu
         */
        _onClickBack: function() {
            // Only stop camera when actually navigating away
            this._stopCameraScanner();
            this._stopQrCapture();
            this._removeDocumentEventListeners();
            this._removeDoubleTapCameraSwitchListener();
            this.do_action({ type: 'ir.actions.client', tag: 'fitness_main_menu', clear_breadcrumbs: true });
        },

        /** Keypad handlers **/
        _onKeypadKey: function (ev) {
            var key = $(ev.currentTarget).data('key');
            var $input = this.$('.o_fitness_member_number');
            var value = ($input.val() || '').toString();
            var MAX_LEN = 100;
            // if (value.length < MAX_LEN) {
            $input.val(value + key);
            // }
        },

        _onKeypadBackspace: function () {
            var $input = this.$('.o_fitness_member_number');
            var value = ($input.val() || '').toString();
            if (value.length) {
                $input.val(value.slice(0, -1));
            }
        },

        _onKeypadClear: function () {
            this.$('.o_fitness_member_number').val('');
        },

        // Scanner controls
        _onStartScan: async function () {
            try {
                await this._startCameraScanner();
                this._setStatus(_t('Scanning... Hold QR code steady.'));
            } catch (err) {
                console.error('Failed to start camera scanner:', err);
                this._setStatus(_t('Unable to start camera: ') + (err && err.message ? err.message : ''));
            }
        },

        _onStopScan: function () {
            this._stopCameraScanner();
            this._setStatus(_t('Validating....'));
        },

        _processQrCodeData: function(payload) {
            return QRScannerUtils.processQrCodeData(payload);
        },

        _getKioskErrorCode: function(errorMessage, fallbackCode) {
            var message = (errorMessage || '').toString().trim();
            if (message.indexOf('QR payload is too large') === 0) {
                return 3;
            }
            return KIOSK_ERROR_CODE_BY_TEXT[message] || fallbackCode || 29;
        },

        _formatKioskError: function(errorMessage, fallbackCode) {
            var code = this._getKioskErrorCode(errorMessage, fallbackCode);
            var publicMessage = KIOSK_ERROR_MESSAGES[code] || KIOSK_ERROR_MESSAGES[29];
            return _t(publicMessage) + ' [Code: ' + code + ']';
        },

        _showError: function(title, message) {
            this._showKioskErrorDialog(title, message);
        },

        _showKioskErrorDialog: function(title, message) {
            var self = this;
            var $dialog = this.$('.o_amore_kiosk_error_dialog');
            if (!$dialog.length) {
                $dialog = $(
                    '<div class="o_amore_kiosk_error_dialog" role="dialog" aria-modal="true">' +
                        '<div class="o_amore_kiosk_error_scrim"></div>' +
                        '<div class="o_amore_kiosk_error_card">' +
                            '<div class="o_amore_kiosk_error_icon_wrap">' +
                                '<span class="o_amore_kiosk_error_burst o_amore_kiosk_error_burst_one"></span>' +
                                '<span class="o_amore_kiosk_error_burst o_amore_kiosk_error_burst_two"></span>' +
                                '<span class="o_amore_kiosk_error_icon">×</span>' +
                            '</div>' +
                            '<h2 class="o_amore_kiosk_error_title"></h2>' +
                            '<p class="o_amore_kiosk_error_message"></p>' +
                            '<button type="button" class="o_amore_kiosk_error_close">Close</button>' +
                        '</div>' +
                    '</div>'
                );
                this.$el.append($dialog);
                $dialog.find('.o_amore_kiosk_error_close').on('click', function() {
                    self._hideKioskErrorDialog();
                    self._qrDecodingEnabled = true;
                    self._startQrCapture();
                });
            }

            $dialog.find('.o_amore_kiosk_error_title').text(title || _t('Unable to scan QR code'));
            $dialog.find('.o_amore_kiosk_error_message').text(message || '');
            $dialog.addClass('o_amore_kiosk_error_dialog_show');
            this._qrDecodingEnabled = true;
            this._startQrCapture();
        },

        _hideKioskErrorDialog: function() {
            this.$('.o_amore_kiosk_error_dialog').removeClass('o_amore_kiosk_error_dialog_show');
        },

        /**
         * Decode camera QR or hardware scanner token payloads through the
         * backend. Kiosk check-in intentionally accepts only encrypted/opaque
         * tokens here, not plain membership barcodes.
         *
         * @param {string} payload
         * @returns {Promise<Object>} processedData
         */
        _decodeQrPayload: function (payload) {
            var raw = (payload || '').toString().trim();

            // In kiosk mode we only support Redis-backed opaque `kq.` tokens.
            // Always send the raw token to the backend to validate.
            return this._rpc({
                model: 'res.partner',
                method: 'kiosk_decrypt_qr_payload',
                args: [raw],
            }).then(function (result) {
                if (result && result.success) {
                    return {
                        success: true,
                        memberNumber: result.member_number,
                        dataType: 'OpaqueRedisToken',
                        decryptedData: result.decrypted_data,
                    };
                }

     
                // Any failure at this point is treated as an invalid scan.
                return {
                    success: false,
                    error: (result && result.error) || 'Decryption failed',
                };
            }).catch(function (err) {
                console.error('Error during kiosk QR decryption RPC:', err);
                return {
                    success: false,
                    error: 'Decryption RPC error',
                };
            });
        },

        /**
         * SILENT code detection handler - no user indication
         * @param {string} payload - Raw camera QR or hardware scanner token
         */
        _onQrDetected: function (payload) {
            // If decoding is disabled, ignore detections but keep camera running
            if (!this._qrDecodingEnabled) {
                return;
            }
            // Debounce protection - prevent multiple rapid scans
            var now = Date.now();
            if (now - this._lastScanTime < this._scanDebounceMs) {
                return;
            }
            this._lastScanTime = now;
            
            // SILENT processing - no user indication
            // Unblur the QR feed upon detection
            this._toggleQrBlur(false);

            var self = this;

            this._decodeQrPayload(payload).then(function (processedData) {
                if (processedData && processedData.success) {
                    // Valid code: process only one at a time
                    self._qrDecodingEnabled = false;
                    // Lookup potential similar members and show portrait selector if ambiguous
                    self._handleAmbiguousMember(processedData.memberNumber, processedData.decryptedData);
                } else {
                    // Invalid code - surface error and keep scanning
                    var errMsg = self._formatKioskError(
                        (processedData && processedData.error) || 'Payload does not look like encrypted token',
                        1
                    );

                    // Show a visible error banner/modal to the user
                    self._showError(_t('Scan Error'), errMsg);

                    // Optionally, update kiosk status text as well
                    self._setStatus(_t('Scan failed: ') + errMsg);

                    // Restart capture and keep decoding enabled to allow another scan
                    self._startQrCapture();
                }
            });
        },

        /**
         * Handle ambiguous member resolution
         * - If exactly one match, proceed
         * - If multiple matches, blur QR preview and show portrait selector
         */
        _handleAmbiguousMember: function(memberNumber, decryptedData) {
            var self = this;
            // Try server-side similar search
            this._rpc({
                model: 'res.partner',
                method: 'kiosk_find_similar_members',
                args: [memberNumber, 6],
            }).then(function(matches) {
                if (!matches || matches.length === 0) {
                    // No match found: show error, keep camera visible but stop decoding
                    self._showError(
                        _t('Member Not Found'),
                        self._formatKioskError(
                            'No matching member was found for this code or membership number. Please try again.',
                            21
                        )
                    );
                    self._setStatus(_t('No matching member found. Ready for next scan.'));
                    // Re-enable decoding and keyboard capture for next scan; camera stays running
                    self._qrDecodingEnabled = true;
                    self._startQrCapture();
                    return;
                }
                if (matches.length === 1) {
                    // Single unambiguous match: use its membership if present
                    var code = matches[0].membership || memberNumber;
                    self._proceedAfterQrScan(code, decryptedData);
                    return;
                }

                // Multiple matches: show modal with portraits (feed remains unblurred after detection)
                self._showAmbiguousModal(matches, function(selected) {
                    var finalCode = (selected && selected.membership) ? selected.membership : memberNumber;
                    self._proceedAfterQrScan(finalCode, decryptedData);
                }, function cancel() {
                    // Restart capture for safety
                    self._startQrCapture();
                });
            }).catch(function() {
                // On error, do not proceed; show error and keep / restart camera
                var errMsg = self._formatKioskError('Unable to validate member. Please try again.', 22);
                self._showError(_t('Error'), errMsg);
                self._setStatus(_t('Member validation failed: ') + errMsg);
                self._qrDecodingEnabled = true;
                self._startQrCapture();

            });
        },

        _showAmbiguousModal: function(matches, onSelect, onCancel) {
            var self = this;
            var $modal = this.$('.o_ambig_member_modal');
            var $grid = $modal.find('.o_member_grid');
            $grid.empty();

            matches.forEach(function(m) {
                var col = $('<div class="col-6 col-md-4 col-lg-3">');
                var card = $('<div class="o_member_card" tabindex="0">');
                card.append($('<img>').attr('src', m.avatar_url || '').attr('alt', m.name || ''));
                card.append($('<div class="o_member_name">').text(m.name || ''));
                if (m.membership) {
                    card.append($('<div class="o_member_code">').text(m.membership));
                }
                card.on('click keypress', function(ev){
                    if (ev.type === 'click' || ev.key === 'Enter') {
                        // Hide modal then callback
                        self._hideModal($modal);
                        if (typeof onSelect === 'function') onSelect(m);
                    }
                });
                col.append(card);
                $grid.append(col);
            });

            // Cancel
            $modal.find('.o_ambig_cancel').off('click').on('click', function(){
                if (typeof onCancel === 'function') onCancel();
            });

            self._showModal($modal);
        },

        /**
         * Handle the next step after a code is successfully scanned - SILENT
         * @param {string} memberNumber - The extracted member number
         * @param {Object} decryptedData - The decrypted/parsed data
         */
        _proceedAfterQrScan: function(memberNumber, decryptedData) {
            // Update the member number input field if it exists
            var $memberInput = this.$('.o_fitness_member_number');
            if ($memberInput.length) {
                $memberInput.val(memberNumber);
            }
            
            // Store the decrypted data for later use
            this._lastDecryptedData = decryptedData;
            
            // Proceed immediately without any delay or user indication
            this._ensureLocationThenCheckIn();
        },

        /**
         * Ensure location is available before proceeding with check-in
         */
        _ensureLocationThenCheckIn: function() {
            var self = this;
            
            // Check if we have location data from the scanned token
            if (this._lastDecryptedData && this._lastDecryptedData.longitude && this._lastDecryptedData.latitude) {
                // Use location from scanned token
                var locationData = {
                    longitude: this._lastDecryptedData.longitude,
                    latitude: this._lastDecryptedData.latitude,
                    source: 'Scanned Code'
                };
                
                // Proceed with check-in using QR location data
                this._performCheckIn(locationData);
                return;
            }
            
            // Otherwise, try to get current location
            if (navigator.geolocation) {
                navigator.geolocation.getCurrentPosition(
                    function(position) {
                        var locationData = {
                            longitude: position.coords.longitude,
                            latitude: position.coords.latitude,
                            source: 'GPS'
                        };
                        self._performCheckIn(locationData);
                    },
                    function(error) {
                        // Location failed, proceed with check-in without location
                        self._performCheckIn(null);
                    },
                    {
                        enableHighAccuracy: true,
                        timeout: 10000,
                        maximumAge: 300000
                    }
                );
            } else {
                // Geolocation not supported, proceed without location
                this._performCheckIn(null);
            }
        },

        /**
         * Process member auto check-in for all activities
         * 
         * NEW STREAMLINED FLOW: Automatically checks in all classes, PT sessions, and gym access
         * then displays results and auto-redirects after 5 seconds.
         */
        _onCheckIn: function () {
            var self = this;
            var $memberInput = this.$('.o_fitness_member_number');
            var $latInput = this.$('.latitude-input');
            var $lngInput = this.$('.longitude-input');
            
            // Check if required elements exist
            var memberNumber = $memberInput.val().trim();
            var latitude = null;
            var longitude = null;
            var latValue = $latInput.length ? parseFloat($latInput.val()) : NaN;
            var lngValue = $lngInput.length ? parseFloat($lngInput.val()) : NaN;

            if (!isNaN(latValue) && !isNaN(lngValue)) {
                latitude = latValue;
                longitude = lngValue;
            } else if (this.current_location &&
                       !isNaN(parseFloat(this.current_location.latitude)) &&
                       !isNaN(parseFloat(this.current_location.longitude))) {
                latitude = parseFloat(this.current_location.latitude);
                longitude = parseFloat(this.current_location.longitude);
            } else if (this._lastDecryptedData &&
                       !isNaN(parseFloat(this._lastDecryptedData.latitude)) &&
                       !isNaN(parseFloat(this._lastDecryptedData.longitude))) {
                latitude = parseFloat(this._lastDecryptedData.latitude);
                longitude = parseFloat(this._lastDecryptedData.longitude);
            }

            // Validate input data
            if (!memberNumber) {
                this._showError(_t('Error'), _t('Please enter your membership number'));
                return;
            }

            if (latitude === null || longitude === null) {
                this._setStatus(_t('Location data is required before check-in.'));
                this._showError(
                    _t('Location Required'),
                    this._formatKioskError('Unable to check in without location data.', 23)
                );
                this._qrDecodingEnabled = true;
                this._startQrCapture();
                return;
            }

            // Store location for later use
            self.current_location.latitude = latitude;
            self.current_location.longitude = longitude;

            // Show processing message
            this._showInfo(_t('Processing'), _t('Checking in all activities, please wait...'));

            // NEW FLOW: Single RPC call to auto check-in all activities
            this._rpc({
                model: 'res.partner',
                method: 'action_check_in',
                args: [memberNumber, latitude, longitude],
            }).then(function(result) {
                // Backend returns a structured dict with success flag.
                // If success is false (e.g. no valid gym package), show error and DO NOT navigate.
                if (!result || result.success === false) {
                    var errMsg = self._formatKioskError((result && result.error) || 'Failed to process check-in', 29);
                    self._showError(_t('Check-in Failed'), errMsg);
                    // Reset QR decoding and allow another attempt if coming from QR flow
                    self._qrDecodingEnabled = true;
                    self._startQrCapture();
                    return;
                }
           
                // Successful check-in: navigate to results screen with the results data
                self.do_action({
                    type: 'ir.actions.client',
                    tag: 'fitness_checkin_results',
                    params: {
                        results: result.result,
                        company_image_url: self.company_image_url,
                    },
                    clear_breadcrumbs: true
                });
            }).catch(function(error) {
                self._showError(_t('Error'), self._formatKioskError('Failed to process check-in', 29));
                self._qrDecodingEnabled = true;
                self._startQrCapture();
            });
        },

        /**
         * Handle retry scan button click - optimized for responsiveness
         */
        _onRetryScan: function() {
            // Re-enable keyboard capture and listeners explicitly
            this._startQrCapture();
            this._addDocumentEventListeners();
            
            // Fast status update
            this._setStatus(_t('Listening for next scan...'));
            
            // Clear any cached elements to ensure fresh state
            this._cachedStatusElements = null;
            // When retrying, re-apply blur if camera is active
            this._toggleQrBlur(true);
        },

        /**
         * Add document-level event listeners for hardware scanners.
         * This ensures keyboard-wedge scanner input is captured regardless of focus.
         */
        _addDocumentEventListeners: function() {
            var self = this;
            
            // Remove any existing listeners first
            this._removeDocumentEventListeners();
            
            // Use a single, optimized event handler for better performance
            this._documentKeyHandler = function(ev) {
                if (ev.type === 'keydown') {
                    self._handleKeyDown(ev);
                }
            };
            
            document.addEventListener('keydown', this._documentKeyHandler, { passive: false, capture: true });
        },

        /**
         * Remove document-level event listeners
         */
        _removeDocumentEventListeners: function() {
            if (this._documentKeyHandler) {
                document.removeEventListener('keydown', this._documentKeyHandler, { passive: false, capture: true });
                this._documentKeyHandler = null;
            }
        },

        /**
         * Add a global double-tap listener for quick camera switching
         */
        _addDoubleTapCameraSwitchListener: function () {
            var self = this;
            this._removeDoubleTapCameraSwitchListener();
            this._doubleTapTouchEndHandler = function (ev) {
                var now = Date.now();
                var delta = now - (self._lastTouchEndAt || 0);
                self._lastTouchEndAt = now;

                if (delta > 0 && delta <= self._doubleTapDelayMs) {
                    if (ev && ev.cancelable) {
                        ev.preventDefault();
                    }
                    self._switchToNextCamera();
                }
            };
            document.addEventListener('touchend', this._doubleTapTouchEndHandler, { passive: false, capture: true });
        },

        /**
         * Remove global double-tap listener
         */
        _removeDoubleTapCameraSwitchListener: function () {
            if (this._doubleTapTouchEndHandler) {
                document.removeEventListener('touchend', this._doubleTapTouchEndHandler, { passive: false, capture: true });
                this._doubleTapTouchEndHandler = null;
            }
        },

        /**
         * Handle document-level keydown events from a hardware scanner.
         */
        _handleKeyDown: function(ev) {
            if (ev.target && ev.target.contentEditable === 'true') {
                return;
            }
            
            // Start QR capture if not already active (only once)
            if (!this._qrScannerActive) {
                this._startQrCapture();
            }

            var key = ev.key;
            if (key === 'Enter' || key === 'Return') {
                if (ev.cancelable) {
                    ev.preventDefault();
                }
                this._handleEnterKey(ev);
                return;
            }

            if (key && key.length === 1) {
                var now = Date.now();
                if (this._qrLastKeyTime && (now - this._qrLastKeyTime) > this._qrScannerIdleResetMs) {
                    this._qrBuffer = '';
                }
                this._qrLastKeyTime = now;
                this._qrBuffer += key;

                if (this._qrBuffer.length > this._qrMaxPayloadLength) {
                    this._qrBuffer = '';
                    this._qrLastKeyTime = 0;
                    this._updateScannerStatusFast(
                        this._formatKioskError('Scanned code is too long. Please try again.', 30),
                        'warning'
                    );
                }
            }
        },

        /**
         * Handle hardware scanner Enter suffix - optimized for performance
         */
        _handleEnterKey: function(ev) {
            if (ev.target && ev.target.contentEditable === 'true') {
                return;
            }
            
            this._processQrData();
        },

        /**
         * Start capturing token data from physical scanner - optimized for speed
         */
        _startQrCapture: function() {
            this._qrScannerActive = true;
            this._qrBuffer = '';
            this._qrCaptureStartTime = Date.now();
            this._qrLastKeyTime = 0;
            
            // Update status indicator only if element exists (avoid DOM queries)
            this._updateScannerStatusFast(_t('Ready to scan QR code or barcode scanner'), 'info');
        },

        /**
         * Process captured hardware scanner token data - optimized for speed
         */
        _processQrData: function() {
            if (!this._qrScannerActive) {
                return;
            }
            
            var scannedData = (this._qrBuffer || '').trim();
            this._qrBuffer = '';
            this._qrLastKeyTime = 0;

            if (!scannedData || scannedData.length < this._qrMinPayloadLength) {
                this._updateScannerStatusFast(_t('Ready to scan QR code or barcode scanner'), 'info');
                return;
            }
            
            // Fast status update without DOM queries
            this._updateScannerStatusFast(_t('Code detected'), 'success');
            
            // Reset scanner state immediately
            this._qrScannerActive = false;
            // Process the scanned token immediately through the same path as camera QR.
            this._onQrDetected(scannedData);
        },

        /**
         * Stop hardware scanner capture - optimized
         */
        _stopQrCapture: function() {
            this._qrScannerActive = false;
            this._qrBuffer = '';
            this._qrLastKeyTime = 0;
        },

        /**
         * Perform the actual check-in process
         * @param {Object} locationData - Location data from QR or GPS
         */
        _performCheckIn: function(locationData) {
            // Set location data if available
            if (locationData) {
                var $latInput = this.$('.latitude-input');
                var $lngInput = this.$('.longitude-input');
                
                if ($latInput.length && $lngInput.length) {
                    $latInput.val(locationData.latitude);
                    $lngInput.val(locationData.longitude);
                }
                
                // Store location for later use
                this.current_location.latitude = parseFloat(locationData.latitude);
                this.current_location.longitude = parseFloat(locationData.longitude);
            }
            
            // Proceed with check-in
            this._onCheckIn();
        },

        /**
         * Clean up when component is destroyed
         */
        destroy: function() {
            this._stopCameraScanner();
            this._stopQrCapture();
            this._removeDocumentEventListeners();
            this._removeDoubleTapCameraSwitchListener();
            this._super.apply(this, arguments);
        }
    });

    return FitnessKioskMode;
});
