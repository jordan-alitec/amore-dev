# -*- coding: utf-8 -*-

{
    'name': 'Amore Mobile API',
    'version': '16.0.1.0.17',
    'icon': '/am_mobile_api/static/description/icon.png',
    'category': 'Amore',
    'summary': 'Mobile API Integration for Amore',
    'description': """
        Mobile API Integration for Amore Fitness Management System
        - Member management
        - Package management
        - Booking system
        - Loyalty points
    """,
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'images': ['static/description/icon.png'],
    'external_dependencies': {
        'python': ['redis'],
    },
    'depends': [
        'base',
        'crm',
        'am_master',
        'am_operation',
        'am_fitness',
        'am_wellness',
        'am_personal_trainer',
        'am_loyalty',
        'am_pos_terminal',
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/mobile_api_data.xml',
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
