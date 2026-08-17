# -*- coding: utf-8 -*-

{
    'name': 'Amore Wellness UI',
    'version': '16.0.0.0.0.1',
    'category': 'Amore',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'summary': 'UI improvements for Amore wellness screens',
    'description': """
Presentation-only improvements for wellness therapy order service and package
sections.
""",
    'depends': ['am_wellness', 'am_wellness_discount'],
    'data': [
        'views/therapy_order.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'am_wellness_ui/static/src/scss/therapy_order.scss',
        ],
    },
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
