# am_unit_test

`am_unit_test` is a dedicated Odoo test addon for the Amore codebase.

## Purpose

The module centralizes automated checks for the custom Amore addons so we can run one installable test package under Odoo 16 instead of scattering ad hoc tests across feature modules.

## Current Coverage

The suite currently covers these areas:

- API key and IP-mapping login checks
- API key lifecycle and request logging
- API log sanitization and usage statistics
- Login branch selection session/cookie behavior
- POS terminal company and context enforcement
- Sale payment deposit and payment wizard guardrails
- Loyalty point allocation and consumption
- Package extension rejection and lifecycle actions
- Locker grid creation and member state helpers
- Stock request state transitions and guardrails
- Commission configuration, range lookup, and achievement helpers
- Discount rule discovery and sale discount helper calculations
- Referral eligibility, voucher creation, and redemption helpers
- Fitness class schedule helper behavior and booking wizard entry points
- PT authentication and booking helper flows
- Wellness booking create/modify wizard flows
- Mobile API controller helper plumbing

## Test Files

- `tests/test_auth_ip.py`
- `tests/test_api_key.py`
- `tests/test_commission.py`
- `tests/test_discount.py`
- `tests/test_fitness.py`
- `tests/test_personal_trainer.py`
- `tests/test_login_branch_selection.py`
- `tests/test_locker.py`
- `tests/test_loyalty.py`
- `tests/test_mobile_api.py`
- `tests/test_referral.py`
- `tests/test_pos_terminal.py`
- `tests/test_package_extension.py`
- `tests/test_sale_payment.py`
- `tests/test_wellness.py`
- `tests/test_stock_request.py`

## How To Run

Use Odoo test mode so the `post_install` tests execute:

```bash
odoo-bin -d <database> -i am_unit_test --test-enable --stop-after-init
```

You can also update the module and run the same suite:

```bash
odoo-bin -d <database> -u am_unit_test --test-enable --stop-after-init
```

## Notes

- The module is intentionally test-only; it does not add business features.
- The suite should grow by adding new `tests/test_*.py` files rather than bloating a single class.
- Browser-only portal/mobile UI journeys still need `HttpCase` or browser-driven tests if we want end-to-end page coverage.
