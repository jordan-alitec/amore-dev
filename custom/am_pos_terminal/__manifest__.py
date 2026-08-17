# -*- coding: utf-8 -*-
{
    'name': 'Amore POS Terminal Context',
    'version': '16.0.1.0.1',
    'category': 'Amore',
    'summary': 'Backend POS terminal context in systray (session-wide, like company)',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'depends': ['web', 'am_master', 'sale_management', 'account'],
    'data': [
        'data/remove_obsolete_am_sale_ui_view.xml',
        'security/ir.model.access.csv',
        'security/pos_terminal_rules.xml',
        'views/am_pos_terminal_views.xml',
        'views/res_users_views.xml',
        'views/sale_order_views.xml',
        'views/account_move_views.xml',
        'views/account_payment_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'am_pos_terminal/static/src/scss/pos_terminal_systray.scss',
            'am_pos_terminal/static/src/xml/pos_terminal_systray.xml',
            'am_pos_terminal/static/src/js/pos_terminal_systray.js',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
