# -*- coding: utf-8 -*-
"""
Migration script to convert peak/peak_periods fields to class_period_type selection field.

This script should be run once after updating the module to migrate existing data.
Migration logic:
- peak = True or peak_periods = True → class_period_type = 'normal'
- peak = False or peak_periods = False → class_period_type = 'non_peak'
"""

import logging

_logger = logging.getLogger(__name__)


def migrate_class_period_type(env):
    """
    Migrate peak/peak_periods boolean fields to class_period_type selection field.
    This function should be called from a post_init_hook in __manifest__.py
    """
    _logger.info("Starting migration: peak/peak_periods → class_period_type")

    # 1. Migrate product.template (peak → class_period_type)
    try:
        products = env['product.template'].search([])
        migrated_count = 0
        for product in products:
            # Only migrate if peak field exists and class_period_type is not set
            if hasattr(product, 'peak') and not product.class_period_type:
                if product.peak:
                    product.class_period_type = 'normal'
                else:
                    product.class_period_type = 'non_peak'
                migrated_count += 1
        _logger.info(f"Migrated {migrated_count} product.template records")
    except Exception as e:
        _logger.error(f"Error migrating product.template: {str(e)}")

    # 2. Migrate class.schedule (peak_periods → class_period_type)
    try:
        schedules = env['class.schedule'].search([])
        migrated_count = 0
        for schedule in schedules:
            # Only migrate if peak_periods field exists and class_period_type is not set
            if hasattr(schedule, 'peak_periods') and not schedule.class_period_type:
                if schedule.peak_periods:
                    schedule.class_period_type = 'normal'
                else:
                    schedule.class_period_type = 'non_peak'
                migrated_count += 1
        _logger.info(f"Migrated {migrated_count} class.schedule records")
    except Exception as e:
        _logger.error(f"Error migrating class.schedule: {str(e)}")

    # 3. Migrate master.schedule (peak_periods → class_period_type)
    try:
        master_schedules = env['master.schedule'].search([])
        migrated_count = 0
        for master in master_schedules:
            # Only migrate if peak_periods field exists and class_period_type is not set
            if hasattr(master, 'peak_periods') and not master.class_period_type:
                if master.peak_periods:
                    master.class_period_type = 'normal'
                else:
                    master.class_period_type = 'non_peak'
                migrated_count += 1
        _logger.info(f"Migrated {migrated_count} master.schedule records")
    except Exception as e:
        _logger.error(f"Error migrating master.schedule: {str(e)}")

    # 4. Migrate service.package (peak_periods → class_period_type)
    try:
        packages = env['service.package'].search([])
        migrated_count = 0
        for package in packages:
            # Only migrate if peak_periods field exists and class_period_type is not set
            if hasattr(package, 'peak_periods') and not package.class_period_type:
                if package.peak_periods:
                    package.class_period_type = 'normal'
                else:
                    package.class_period_type = 'non_peak'
                migrated_count += 1
        _logger.info(f"Migrated {migrated_count} service.package records")
    except Exception as e:
        _logger.error(f"Error migrating service.package: {str(e)}")

    _logger.info("Migration completed: peak/peak_periods → class_period_type")

