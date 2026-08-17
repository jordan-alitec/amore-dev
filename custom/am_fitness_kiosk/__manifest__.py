# -*- coding: utf-8 -*-

{
    'name': 'Amore Fitness Kiosk',
    'version': '16.0.0.0.0.18',
    'category': 'Alitec',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'summary': 'Fitness Kiosk Module',
    'sequence': 0,
    'description': """Fitness Kiosk Module""",
    'depends' : [
        "am_fitness",
        "am_master",
        "am_personal_trainer",
        "am_sale_referral",
    ],
    'data': [
        'data/member_checkin_sequence.xml',
        'data/member_checkin_cron.xml',
        'views/fitness_kiosk_views.xml',
        'views/public_kiosk_templates.xml',
        'views/class_period_views.xml',
        'views/res_company_views.xml',
        'views/member_checkin_views.xml',
        'views/res_partner_views.xml',
        'wizards/wiz_member_checkin.xml',
        'security/ir.model.access.csv',
    ],
    'assets': {
        'web.assets_backend': [
            # Base classes and utilities (load first)
            'am_fitness_kiosk/static/src/js/base_fitness_component.js',
            # Component files
            'am_fitness_kiosk/static/src/js/fitness_main_menu.js',
            'am_fitness_kiosk/static/src/js/fitness_checkin_results.js',
            'am_fitness_kiosk/static/src/js/fitness_booking_list.js',
            'am_fitness_kiosk/static/src/js/fitness_checkin_success.js',
            # Main entry point (load last)
            'am_fitness_kiosk/static/src/js/kiosk_mode.js',
            'am_fitness_kiosk/static/src/js/public_kiosk_bootstrap.js',
            'am_fitness_kiosk/static/src/scss/kiosk_mode.scss',
            # XML templates (common first, then components, then legacy)
            'am_fitness_kiosk/static/src/xml/fitness_common.xml',
            'am_fitness_kiosk/static/src/xml/fitness_header.xml',
            'am_fitness_kiosk/static/src/xml/fitness_main_menu.xml',
            'am_fitness_kiosk/static/src/xml/fitness_checkin_results.xml',
            'am_fitness_kiosk/static/src/xml/fitness_booking_list.xml',
            'am_fitness_kiosk/static/src/xml/fitness_checkin_success.xml',
        ],
        'web.assets_qweb': [
            # XML templates (common first, then components, then legacy)
            'am_fitness_kiosk/static/src/xml/fitness_common.xml',
            'am_fitness_kiosk/static/src/xml/fitness_header.xml',
            'am_fitness_kiosk/static/src/xml/fitness_main_menu.xml',
            'am_fitness_kiosk/static/src/xml/fitness_checkin_results.xml',
            'am_fitness_kiosk/static/src/xml/fitness_booking_list.xml',
            'am_fitness_kiosk/static/src/xml/fitness_checkin_success.xml',
        ],
        'web.qunit_suite_tests': [
            'am_fitness_kiosk/static/tests/fitness_main_menu_tests.js',
        ],
    },
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
    'post_init_hook': 'post_init_hook',
}
