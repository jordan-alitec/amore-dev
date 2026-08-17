# Amore Module Dependencies

This document describes the module architecture and dependencies for the Amore project.

## Viewing the Diagram

The Mermaid diagram is available in `module_dependencies.mmd`. You can view it using:
- VS Code with Mermaid extension
- Online viewers like [Mermaid Live Editor](https://mermaid.live/)
- GitHub (automatically renders .mmd files)

## Module Categories

### 🟢 Core Foundation Modules
- **am_master**: Base module for the Amore system (depends on Odoo core modules)
- **am_operation**: Core operations module (depends on am_master)

These are the foundation modules that most other modules depend on.

### 🟡 Business Domain Modules
- **am_fitness**: Fitness center management (classes, bookings, lockers)
- **am_fitness_kiosk**: Kiosk interface for fitness check-ins
- **am_fitness_monitor**: Real-time monitoring dashboard for fitness activities
- **am_wellness**: Wellness/spa services booking and management
- **am_personal_trainer**: Personal training session management

### 🟠 Sale & Payment Modules
- **am_sale_discount**: Discount management for sales
- **am_sale_payment**: Payment processing and tracking
- **am_sale_cancel**: Sale cancellation handling
- **am_sale_commission**: Commission calculation for sales staff
- **am_sale_commission_payroll**: Payroll integration for commissions
- **am_sale_ui**: User interface for sales operations

### 🟣 Package & Conversion Modules
- **am_package_conversion**: Package conversion and transformation
- **am_package_migration**: Legacy package data migration
- **am_package_conversion_payment**: *(Auto-install)* Glue module for package conversion + payment
- **am_sale_discount_package_conversion**: *(Auto-install)* Glue module for discounts + package conversion

### 🔵 UI & Customer Interface Modules
- **am_partner_ui**: Customer/partner interface and management
- **am_partner_summary**: Customer summary views and reports
- **am_combined_booking_view**: Unified booking view across fitness, wellness, and PT

### 🔴 Integration Modules
- **am_mobile_api**: REST API for mobile applications
- **am_account_webservice**: Accounting system webservice integration
- **am_odoo_accounting_integration**: Integration with Odoo accounting

### 📊 Other Business Modules
- **am_loyalty**: Loyalty program management
- **am_locker**: Locker management and assignment
- **am_corporate_sale**: Corporate/B2B sales handling
- **am_gift_voucher**: Gift voucher sales and redemption
- **am_wellness_discount**: Wellness-specific discount rules
- **am_business_report**: Business intelligence and reporting
- **amore_print**: Print templates and document generation

### ⚙️ Utility Modules
- **am_demo_data**: Demo/test data for development
- **ac_action_server_extended**: Extended server actions
- **chatter_logs_exact_datetime**: Enhanced datetime display in chatter

### 🔷 Glue Modules (Auto-install)
These modules automatically install when their dependencies are met:
- **am_package_conversion_payment**: Bridges package conversion + payment
- **am_sale_commission_payment**: Bridges commission + payment
- **am_sale_discount_package_conversion**: Bridges discounts + package conversion

## Dependency Levels

### Level 0: External Dependencies
- Odoo Core: `base`, `sale`, `account`, `hr`, `contacts`, `mail`, `web`, etc.
- Odoo Enterprise: `account_accountant`, `payroll`, `sale_management`
- Third-party: `web_ir_actions_act_window_message`, `web_view_calendar_column`, `web_calendar_slot_duration`

### Level 1: Foundation
- `am_master` (depends only on Odoo core)

### Level 2: Core Operations
- `am_operation` (depends on am_master)

### Level 3: Basic Features
- `am_sale_discount`
- `am_sale_payment`
- `am_locker`
- `am_corporate_sale`

### Level 4: Package Management
- `am_package_conversion` (depends on am_sale_discount)
- `am_package_migration`

### Level 5: Advanced Features
- `am_fitness` (depends on: am_master, am_operation, am_sale_discount, am_package_conversion, am_locker)
- `am_wellness` (depends on am_package_conversion)
- `am_personal_trainer`
- `am_loyalty`
- `am_sale_commission`

### Level 6+: Specialized & Integration
- `am_mobile_api` (7 custom module dependencies)
- `am_partner_ui` (7 custom module dependencies)
- `am_combined_booking_view`
- `am_business_report`

## Key Insights

### Most Connected Modules
1. **am_master** - Core dependency for 27 modules
2. **am_operation** - Core dependency for 24 modules
3. **am_sale_discount** - Used by 9 modules
4. **am_package_conversion** - Used by 7 modules

### Most Complex Modules (Most Dependencies)
1. **am_mobile_api** - 8 dependencies
2. **am_partner_ui** - 7 dependencies
3. **am_fitness** - 7 dependencies
4. **am_business_report** - 6 dependencies

### Installation Order Recommendation
When installing modules, follow this order to avoid dependency issues:

1. Install Odoo core modules first
2. Install `am_master`
3. Install `am_operation`
4. Install `am_sale_discount` and `am_sale_payment`
5. Install `am_package_conversion`
6. Install domain modules (`am_fitness`, `am_wellness`, `am_personal_trainer`)
7. Install specialized modules as needed
8. Glue modules will auto-install when dependencies are met

## Module Interaction Patterns

### The Sale Flow
```
am_master → am_operation → am_sale_discount → am_package_conversion
                                  ↓                      ↓
                           am_sale_payment → am_package_conversion_payment
                                  ↓
                           am_sale_cancel
```

### The Fitness Domain
```
am_fitness → am_fitness_kiosk → am_fitness_monitor
```

### The Commission Flow
```
am_sale_commission → am_sale_commission_payment
                  → am_sale_commission_payroll
```

## Notes

- **Auto-install modules** (glue modules) are indicated with dashed borders in the diagram
- All modules in the `custom/` directory are custom developments for the Amore project
- External dependencies (Odoo core, enterprise, and third-party) are shown for completeness
- The `chatter_logs_exact_datetime` module has no dependencies and can be installed independently

## Maintenance Guidelines

1. **Before modifying am_master or am_operation**: Consider the impact on 20+ dependent modules
2. **When adding new modules**: Determine the appropriate level in the dependency hierarchy
3. **Avoid circular dependencies**: Use the diagram to verify no cycles are introduced
4. **Glue modules**: Consider creating auto-install glue modules when two independent modules need integration
