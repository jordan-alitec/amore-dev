# -*- coding: utf-8 -*-

{
    "name": "Amore Unit Test",
    "version": "16.0.1.0.4",
    "category": "Alitec",
    "summary": "Centralized automated test suite for Amore custom modules",
    "description": """
        Dedicated test addon that groups the Amore regression and integration
        scenarios under a single installable module.
    """,
    "author": "Alitec Pte Ltd",
    "website": "www.alitec.sg",
    "depends": [
        "base",
        "mail",
        "web",
        "am_master",
        "am_fitness",
        "am_personal_trainer",
        "am_pos_terminal",
        "am_operation",
        "am_auth_ip",
        "am_login_branch_selection",
        "am_mobile_api",
        "am_sale_commission",
        "am_sale_discount",
        "am_sale_referral",
        "am_sale_payment",
        "am_loyalty",
        "am_locker",
        "am_stock_request",
        "am_wellness",
        "am_employee_role_import",
    ],
    "data": [],
    "installable": True,
    "application": False,
    "auto_install": False,
    "license": "LGPL-3",
}
