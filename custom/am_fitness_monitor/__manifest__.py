# -*- coding: utf-8 -*-

{
    'name': 'Amore Fitness Check-In Monitor',
    'version': '16.0.0.0.0.13',
    'category': 'Amore',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'summary': 'Real-time check-in monitoring for fitness facilities',
    'sequence': 0,
    'description': """Fitness Check-In Monitor""",
    'depends' : [
        'base',
        'web',
        'bus',
        'am_fitness',
        'am_fitness_kiosk',
     ],
    'data': [
        'security/monitor_security.xml',
        'security/ir.model.access.csv',
        'views/res_company_views.xml',
        'views/monitor_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'am_fitness_monitor/static/src/js/monitor_mode.js',
            'am_fitness_monitor/static/src/xml/monitor_templates.xml',
            'am_fitness_monitor/static/src/css/monitor_style.css',
        ],
        'web.qunit_suite_tests': [
            'am_fitness_monitor/static/tests/monitor_mode_tests.js',
        ],
    },
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
