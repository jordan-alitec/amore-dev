# -*- coding: utf-8 -*-

{
    'name': 'Amore Locker Management',
    'version': '16.0.1.0.1',
    'icon': '/am_locker/static/description/icon.png',
    'category': 'Amore',
    'summary': 'Locker Management System for Amore',
    'description': """
        Locker Management System for Amore Fitness Management System
        - Locker allocation and management
        - Member locker assignments
        - Locker status tracking
        - Rental management
    """,
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'images': ['static/description/icon.png'],
    'depends': [
        'am_master', 'am_operation',
    ],
    'data': [
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'views/locker_branch_config.xml',
        'views/res_partner_view.xml',
        'views/locker.xml',
        'views/sale.xml',
        'views/res_config_settings_views.xml',
        'wizards/wiz_update_member_locker_view.xml',
        'wizards/wiz_renew_rental_view.xml',
        'wizards/wiz_transfer_locker_view.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'am_locker/static/src/js/locker_action.js',
            'am_locker/static/src/xml/locker_templates.xml',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}