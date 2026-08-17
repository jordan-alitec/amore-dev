/**
 * Fitness Kiosk Mode JavaScript Module - Main Entry Point
 * 
 * This module serves as the main entry point for the fitness kiosk system.
 * It imports and registers all kiosk components with Odoo's action registry.
 * 
 * Key Components:
 * - FitnessMainMenu: Initial kiosk interface
 * - FitnessCheckinResults: Results display after check-in
 * - FitnessBookingList: Legacy booking list (deprecated)
 * - FitnessCheckinSuccess: Legacy success component (deprecated)
 * 
 * @author Alitec PTE LTD
 */

odoo.define('am_fitness_kiosk.kiosk_mode', function (require) {
    "use strict";

    var core = require('web.core');

    // Import all components
    var FitnessMainMenu = require('am_fitness_kiosk.fitness_main_menu');
    var FitnessCheckinResults = require('am_fitness_kiosk.fitness_checkin_results');
    var FitnessBookingList = require('am_fitness_kiosk.fitness_booking_list');
    var FitnessCheckinSuccess = require('am_fitness_kiosk.fitness_checkin_success');

    // Register all components with Odoo's action registry
    core.action_registry.add('fitness_main_menu', FitnessMainMenu);
    core.action_registry.add('fitness_checkin_results', FitnessCheckinResults);
    
    // Legacy registrations for backward compatibility
    core.action_registry.add('fitness_booking_list', FitnessBookingList);
    core.action_registry.add('fitness_checkin_success', FitnessCheckinSuccess);

    // Export components for potential external use
    return {
        FitnessMainMenu: FitnessMainMenu,
        FitnessCheckinResults: FitnessCheckinResults,
        // Legacy exports
        FitnessBookingList: FitnessBookingList,
        FitnessCheckinSuccess: FitnessCheckinSuccess
    };
});
