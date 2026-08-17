/**
 * Base Fitness Component
 * 
 * Provides common functionality for all fitness kiosk components including:
 * - Clock updates
 * - Status messages
 * - Notifications
 * - Common UI utilities
 * 
 * @author Alitec PTE LTD
 */

odoo.define('am_fitness_kiosk.base_fitness_component', function (require) {
    "use strict";

    var AbstractAction = require('web.AbstractAction');
    var ajax = require('web.ajax');
    var core = require('web.core');
    var _t = core._t;

    /**
     * Base class for all fitness kiosk components
     * Provides common functionality that can be inherited
     */
    var BaseFitnessComponent = AbstractAction.extend({
        /**
         * Initialize base component
         * @param {Object} parent - Parent widget
         * @param {Object} action - Action configuration
         */
        init: function (parent, action) {
            this._super.apply(this, arguments);
            this._clockInterval = null;
        },

        /**
         * In the public kiosk shell there is no authenticated /web session, so
         * route the small allowlisted kiosk RPC surface through the public
         * company-specific controller instead of /web/dataset/call_kw.
         */
        _rpc: function (params, options) {
            var kiosk = window.amoreKiosk || false;
            if (kiosk && kiosk.registry && params && params.model && params.method) {
                return ajax.jsonRpc(
                    '/amore/kiosk/' + encodeURIComponent(kiosk.registry) + '/rpc',
                    'call',
                    {
                        model: params.model,
                        method: params.method,
                        args: params.args || [],
                        kwargs: params.kwargs || {},
                    }
                );
            }
            return this._super.apply(this, arguments);
        },

        /**
         * Start clock updates after rendering
         */
        start: function () {
            var self = this;
            return this._super.apply(this, arguments).then(function () {
                self._startClock();
            });
        },

        /**
         * Start the clock update interval
         */
        _startClock: function() {
            var self = this;
            var $clock = this.$('.o_hr_attendance_clock');
            if ($clock.length) {
                this._updateClock();
                this._clockInterval = setInterval(function() {
                    self._updateClock();
                }, 500);
            }
        },

        /**
         * Stop the clock update interval
         */
        _stopClock: function() {
            if (this._clockInterval) {
                clearInterval(this._clockInterval);
                this._clockInterval = null;
            }
        },

        /**
         * Update the displayed clock time
         */
        _updateClock: function() {
            var $clock = this.$('.o_hr_attendance_clock');
            if ($clock.length) {
                $clock.text(new Date().toLocaleTimeString());
            }
        },

        /**
         * Set status message
         * @param {string} text - Status text to display
         */
        _setStatus: function (text) {
            var $status = this.$('.o_kiosk_status');
            if ($status.length) {
                $status.text(text || '');
            }
        },

        /**
         * Update scanner status indicator
         * @param {string} text - Status text
         * @param {string} type - Status type (success, error, processing, warning)
         */
        _updateScannerStatus: function(text, type) {
            var $statusText = this.$('.o_scanner_status_text');
            var $statusIcon = this.$('.o_scanner_status_icon');
            
            if ($statusText.length) {
                $statusText.text(text);
            }
            
            if ($statusIcon.length) {
                // Remove existing classes
                $statusIcon.removeClass('text-success text-danger text-warning text-info');
                
                // Add appropriate class based on type
                switch(type) {
                    case 'success':
                        $statusIcon.addClass('text-success');
                        break;
                    case 'error':
                        $statusIcon.addClass('text-danger');
                        break;
                    case 'processing':
                        $statusIcon.addClass('text-info');
                        break;
                    case 'warning':
                        $statusIcon.addClass('text-warning');
                        break;
                }
            }
        },

        /**
         * Fast status update without DOM queries - for performance-critical operations
         * @param {string} status - Status text to display
         * @param {string} type - Status type (success, error, warning, info)
         */
        _updateScannerStatusFast: function(status, type) {
            // Cache DOM elements on first use to avoid repeated queries
            if (!this._cachedStatusElements) {
                this._cachedStatusElements = {
                    $statusIcon: this.$('.o_scanner_status_icon'),
                    $statusText: this.$('.o_scanner_status_text')
                };
            }
            
            var $statusIcon = this._cachedStatusElements.$statusIcon;
            var $statusText = this._cachedStatusElements.$statusText;
            
            if (!$statusIcon.length || !$statusText.length) {
                return;
            }
            
            // Fast update without class manipulation for common cases
            if (type === 'success') {
                $statusText.text(status);
                $statusIcon.removeClass('text-danger text-warning text-info').addClass('text-success');
            } else if (type === 'info') {
                $statusText.text(status);
                $statusIcon.removeClass('text-success text-danger text-warning').addClass('text-info');
            } else {
                // Fallback to full update for other types
                this._updateScannerStatus(status, type);
            }
        },

        /**
         * Show success notification
         * @param {string} title - Success title
         * @param {string} message - Success message
         */
        _showSuccess: function(title, message) {
            this.displayNotification({
                title: title,
                message: message,
                type: 'success'
            });
        },

        /**
         * Show info notification
         * @param {string} title - Info title
         * @param {string} message - Info message
         */
        _showInfo: function(title, message) {
            this.displayNotification({
                title: title,
                message: message,
                type: 'info'
            });
        },

        /**
         * Show error notification to user
         * @param {string} title - Error title
         * @param {string} message - Error message
         */
        _showError: function(title, message) {
            this.displayNotification({
                title: title,
                message: message,
                type: 'danger'
            });
        },

        /**
         * Show modal using Bootstrap
         * @param {jQuery} $modal - Modal jQuery element
         */
        _showModal: function($modal) {
            try {
                // Bootstrap 5 modal
                var modal = new bootstrap.Modal($modal[0]);
                modal.show();
                $modal.data('bs.instance', modal);
            } catch (e) {
                $modal.show();
            }
        },

        /**
         * Hide modal
         * @param {jQuery} $modal - Modal jQuery element
         */
        _hideModal: function($modal) {
            try {
                var instance = $modal.data('bs.instance');
                if (instance) {
                    instance.hide();
                } else {
                    $modal.hide();
                }
            } catch (e) {
                $modal.hide();
            }
        },

        /**
         * Clean up when component is destroyed
         */
        destroy: function() {
            this._stopClock();
            this._super.apply(this, arguments);
        }
    });

    return BaseFitnessComponent;
});
