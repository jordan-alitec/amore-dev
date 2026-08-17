/**
 * Legacy Success Component
 * 
 * DEPRECATED: Kept for backward compatibility.
 * Use FitnessCheckinResults instead.
 * 
 * @author Alitec PTE LTD
 */

odoo.define('am_fitness_kiosk.fitness_checkin_success', function (require) {
    "use strict";

    var BaseFitnessComponent = require('am_fitness_kiosk.base_fitness_component');

    /**
     * Legacy Success Component
     * DEPRECATED: Use FitnessCheckinResults instead
     */
    var FitnessCheckinSuccess = BaseFitnessComponent.extend({
        contentTemplate: 'FitnessCheckinSuccess',

        events: {
            'click .o_fitness_button_dismiss': '_onClickDismiss'
        },

        init: function (parent, action) {
            this._super.apply(this, arguments);
            this.member = (action.params || {}).member || false;
            this.booking = (action.params || {}).booking || false;
            console.warn('FitnessCheckinSuccess is deprecated. Use FitnessCheckinResults instead.');
        },

        _onClickDismiss: function() {
            this.do_action({
                type: 'ir.actions.client',
                tag: 'fitness_main_menu',
                clear_breadcrumbs: true
            });
        }
    });

    return FitnessCheckinSuccess;
});
