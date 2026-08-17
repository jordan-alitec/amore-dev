/**
 * Legacy Booking List Component
 * 
 * DEPRECATED: This component is kept for backward compatibility
 * but the new flow uses FitnessCheckinResults instead.
 * 
 * @author Alitec PTE LTD
 */

odoo.define('am_fitness_kiosk.fitness_booking_list', function (require) {
    "use strict";

    var BaseFitnessComponent = require('am_fitness_kiosk.base_fitness_component');

    /**
     * Legacy Booking List Component
     * DEPRECATED: Use the new auto check-in flow instead
     */
    var FitnessBookingList = BaseFitnessComponent.extend({
        contentTemplate: 'FitnessBookingList',

        events: {
            'click .o_fitness_back_button': '_onClickBack',
            'click .o_fitness_do_checkin': '_onDoCheckin',
            'click .o_fitness_gym_enter': '_onGymEnter',
            'click .o_fitness_checkin_all': '_onCheckInAll',
            'click .o_pt_do_checkin': '_onCheckInPT'
        },

        /**
         * Initialize booking list component (legacy)
         */
        init: function (parent, action) {
            this._super.apply(this, arguments);
            var params = action.params || {};
            
            // Extract and validate member data
            this.partner = params.partner || false;
            this.bookings = params.bookings || [];
            this.pt_bookings = params.pt_bookings || [];
            this.gymPackage = params.gymPackage || false;
            this.location = params.location || { latitude: null, longitude: null, error: null };

            // Ensure partner name is available
            if (this.partner && !this.partner.name) {
                this.partner.name = '';
            }

            // Ensure booking data integrity
            this._validateBookingData();
        },

        /**
         * Validate and sanitize booking data (legacy)
         */
        _validateBookingData: function() {
            // Validate class bookings
            if (this.bookings && this.bookings.length) {
                this.bookings.forEach(function(booking) {
                    booking.class_name = booking.class_name || '';
                    booking.class_datetime = booking.class_datetime || '';
                });
            }

            // Validate trainer bookings
            if (this.pt_bookings && this.pt_bookings.length > 0) {
                this.pt_bookings.forEach(function(booking) {
                    booking.trainer_name = booking.trainer_name || '';
                    booking.state = booking.state || '';
                    booking.start_time = booking.start_time || '';
                    booking.end_time = booking.end_time || '';
                    booking.id = booking.id || '';
                });
            }
        },

        willStart: async function () {
            await this._super(...arguments);
            // Legacy compatibility - redirect to new flow
            console.warn('FitnessBookingList is deprecated. Use the new auto check-in flow instead.');
        },

        _onClickBack: function() {
            this.do_action({
                type: 'ir.actions.client',
                tag: 'fitness_main_menu',
                clear_breadcrumbs: true
            });
        },

        // Legacy methods kept for compatibility but deprecated
        _onDoCheckin: function(ev) { 
            console.warn('Legacy method: Use auto check-in flow instead'); 
        },
        _onCheckInPT: function(ev) { 
            console.warn('Legacy method: Use auto check-in flow instead'); 
        },
        _onGymEnter: function() { 
            console.warn('Legacy method: Use auto check-in flow instead'); 
        },
        _onCheckInAll: function() { 
            console.warn('Legacy method: Use auto check-in flow instead'); 
        }
    });

    return FitnessBookingList;
});
