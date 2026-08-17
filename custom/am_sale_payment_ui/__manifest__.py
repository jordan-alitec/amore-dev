# -*- coding: utf-8 -*-

{
    'name': 'Amore Payment UI',
    'version': '16.0.0.0.0.3',
    'category': 'Amore',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'summary': 'UI improvements for Amore payment selection',
    'description': """
Improve the payment wizard UI using the existing journal payment category
configuration.
""",
    'depends': ['am_sale_payment', 'am_package_conversion_payment'],
    'data': [
        'security/ir.model.access.csv',
        'views/wiz_sale_payment.xml',
        'views/wiz_invoice_payment.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'am_sale_payment_ui/static/src/scss/payment_selector.scss',
        ],
    },
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
