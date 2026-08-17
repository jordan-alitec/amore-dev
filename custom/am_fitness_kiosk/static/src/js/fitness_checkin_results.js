/**
 * Fitness Check-in Results Component
 * 
 * Displays the results of all auto check-in activities and automatically 
 * redirects back to main menu after a specified delay.
 * 
 * @author Alitec PTE LTD
 */

odoo.define('am_fitness_kiosk.fitness_checkin_results', function (require) {
    "use strict";

    var BaseFitnessComponent = require('am_fitness_kiosk.base_fitness_component');
    var core = require('web.core');
    var session = require('web.session');
    var _t = core._t;

    /**
     * Check-in Results Component
     * Displays the results of all auto check-in activities
     */
    var FitnessCheckinResults = BaseFitnessComponent.extend({
        contentTemplate: 'FitnessCheckinResults',

        events: {
            'click .o_fitness_button_dismiss': '_onClickDismiss'
        },

        /**
         * Initialize results component
         * @param {Object} parent - Parent widget
         * @param {Object} action - Action configuration with results data
         */
        init: function (parent, action) {
            this._super.apply(this, arguments);
            var params = action.params || {};
            // Use provided results if any; otherwise fall back to sample data for UI testing
            this.results = params.results || FitnessCheckinResults.getSampleResults();
            this.isSafeResult = FitnessCheckinResults.isSafeResult(this.results);
            this.autoRedirect = this.isSafeResult;
            this.redirectDelay = params.redirectDelay || 15000;
            this.company_image_url = params.company_image_url;
            this.declaration_pending = false;
            this.redirectTimer = null;
            this.resultClockTimer = null;
            this._dismissed = false;
            this.timeRemaining = Math.ceil(this.redirectDelay / 1000);
            this.result_time_label = '';
            this.result_date_label = '';
            
            // Format check-in timestamp
            if (this.results) {
                var now = new Date();
                var days = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
                var months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
                var dayName = days[now.getDay()];
                var monthName = months[now.getMonth()];
                var day = now.getDate();
                var hours = now.getHours();
                var minutes = now.getMinutes();
                var period = hours >= 12 ? 'PM' : 'AM';
                hours = hours % 12;
                hours = hours ? hours : 12; // 0 should be 12
                minutes = minutes < 10 ? '0' + minutes : minutes;
                this.checkinTimestamp = dayName + ', ' + monthName + ' ' + day + ' • ' + hours + ':' + minutes + ' ' + period;

                // Precompute rows for dynamic layout:
                // - If 1–2 activities: single column (handled in template)
                // - If 3–6 activities: two rows with dynamic columns:
                //   * Top row = odd positions (1,3,5)
                //   * Bottom row = even positions (2,4,6)
                if (this.results.activities && this.results.activities.length > 2) {
                    var topRow = [];
                    var bottomRow = [];
                    this.results.activities.forEach(function (act, index) {
                        var pos = index + 1;
                        if (pos % 2 === 1) {
                            topRow.push(act);
                        } else {
                            bottomRow.push(act);
                        }
                    });
                    this.results.topRowActivities = topRow;
                    this.results.bottomRowActivities = bottomRow;
                }
            }
        },

        willStart: async function () {
            await this._super(...arguments);
            if (this.company_image_url) {
                return;
            }

            try {
                const companyInfo = await this._rpc({
                    model: 'res.users',
                    method: 'get_current_company_info',
                    context: session.user_context,
                });

                if (companyInfo) {
                    this.company_image_url = '/web/image?model=res.company&id=' + companyInfo.id + '&field=logo';
                }
            } catch (error) {
                console.error('Failed to fetch result screen company information:', error);
            }
        },

        /**
         * Initialize UI after rendering and start auto-redirect countdown
         */
        start: function () {
            var self = this;
            return this._super.apply(this, arguments).then(function () {
                // Start auto-redirect countdown if enabled
                if (self.autoRedirect) {
                    self._startAutoRedirect();
                }
                self._startResultClock();

                // // Show declaration reminder if not signed no longer need to show this modal
                // try {
                //     if (self.results && self.results.declaration === false) {
                //         console.log('raised');
                //         var $modal = self.$('#declarationReminderModal');
                //         if ($modal && $modal.length) {
                //             if (window.bootstrap && bootstrap.Modal) {
                //                 var modal = new bootstrap.Modal($modal[0], { backdrop: 'static', keyboard: false });
                //                 modal.show();
                //                 $modal.find('.o_declaration_ack').off('click').on('click', function(){
                //                     modal.hide();
                //                 });
                //             } else {
                //                 // Fallback: manually show modal
                //                 $modal.addClass('show').css('display', 'block').attr('aria-modal', 'true');
                //                 var $backdrop = $('<div class="modal-backdrop fade show"></div>');
                //                 $('body').append($backdrop);
                //                 $modal.find('.o_declaration_ack').off('click').on('click', function(){
                //                     $modal.removeClass('show').css('display', 'none').removeAttr('aria-modal');
                //                     $backdrop.remove();
                //                 });
                //             }
                //         } else {
                //             console.warn('Declaration modal HTML not found in DOM.');
                //         }
                //     }
                // } catch (e) {
                //     console.warn('Declaration reminder modal error', e);
                // }
            });
        },

        /**
         * Start the auto-redirect countdown timer
         */
        _startAutoRedirect: function() {
            var self = this;
            
            // Update countdown display immediately
            this._updateCountdown();
            
            // Set up the countdown timer
            this.redirectTimer = setInterval(function() {
                self.timeRemaining--;
                self._updateCountdown();
                
                if (self.timeRemaining <= 0) {
                    clearInterval(self.redirectTimer);
                    self.redirectTimer = null;
                    self._onClickDismiss();
                }
            }, 1000);
        },

        /**
         * Update the countdown display
         */
        _updateCountdown: function() {
            var countdownElement = this.$('.o_countdown_timer');
            if (countdownElement.length) {
                countdownElement.text(this.timeRemaining);
            }
        },

        /**
         * Clean up timers when component is destroyed
         */
        destroy: function() {
            if (this.redirectTimer) {
                clearInterval(this.redirectTimer);
                this.redirectTimer = null;
            }
            if (this.resultClockTimer) {
                clearInterval(this.resultClockTimer);
                this.resultClockTimer = null;
            }
            this._super.apply(this, arguments);
        },

        _startResultClock: function() {
            var self = this;
            this._updateResultClock();
            this.resultClockTimer = setInterval(function() {
                self._updateResultClock();
            }, 1000);
        },

        _updateResultClock: function() {
            var now = new Date();
            var $time = this.$('.o_amore_results_time');
            var $date = this.$('.o_amore_results_date');

            if ($time.length) {
                $time.text(now.toLocaleTimeString([], {
                    hour: 'numeric',
                    minute: '2-digit',
                }));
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

        /**
         * Dismiss results screen and return to the landing menu.
         */
        _onClickDismiss: function() {
            if (this._dismissed) {
                return;
            }
            this._dismissed = true;
            // Clear timer if still running
            if (this.redirectTimer) {
                clearInterval(this.redirectTimer);
                this.redirectTimer = null;
            }
            
            this.do_action({
                type: 'ir.actions.client',
                tag: 'fitness_main_menu',
                clear_breadcrumbs: true
            });
        }
    });

    FitnessCheckinResults.isSafeResult = function (result) {
        if (!result || typeof result !== 'object') {
            return false;
        }
        return Object.keys(result).sort().join(',') === 'checkin_id,message,status' &&
            typeof result.status === 'string' &&
            typeof result.message === 'string';
    };

    /**
     * Helper to provide sample result data for UI testing.
     * You can reuse this JSON to open the screen from another action.
     */
    FitnessCheckinResults.getSampleResults = function () {
        return {
            member_name: 'Zhang Linghe',
            declaration: true,
            membership_id: 'BJ107789',
            partner_id: 123456,
            avatar_url: '/am_fitness_kiosk/static/src/img/sample-pofile-pic.png',
            timeblock_start: '01:00PM',
            timeblock_end: '04:00PM',
            activities: [
                {
                    name: 'Yogasana',
                    instructor: 'Ariana Grande',
                    start_time: '01:00PM',
                    end_time: '02:00PM',
                    spot: '20',
                    type: 'class',
                },
                {
                    name: 'Zumba',
                    instructor: 'Zuvia Tan',
                    start_time: '02:00PM',
                    end_time: '03:00PM',
                    spot: '10',
                    type: 'class',
                },
                {
                    name: 'Personal Training',
                    instructor: 'Alex Trainer',
                    start_time: '03:00PM',
                    end_time: '04:00PM',
                    spot: '1',
                    type: 'pt',
                },
                {
                    name: 'Pilates',
                    instructor: 'Grace Lee',
                    start_time: '04:00PM',
                    end_time: '05:00PM',
                    spot: '5',
                    type: 'class',
                },
                {
                    name: 'Spin Class',
                    instructor: 'Jordan Lim',
                    start_time: '05:00PM',
                    end_time: '06:00PM',
                    spot: '8',
                    type: 'class',
                },
                {
                    name: 'Gym Entry',
                    type: 'gym',
                },
            ],
        };
    };

    return FitnessCheckinResults;
});
