# -*- coding: utf-8 -*-

{
    'name': 'Amore Print PDF of invoice',
    'version': '16.0.0.6',
    'summary': 'Module for PDF of invoice with payment informations',
    'description': """PDF of invoice with payment information""",
    'license': 'LGPL-3',
    'author': 'Alitec Pte Ltd',
    'category': 'Alitec',
    'depends': ['mail', 'am_master', 'am_operation', 'am_sale_payment'],
    'data': [
        'views/res_config_settings_views.xml',
        'report/sale_receipt_template.xml',
        'report/sale_receipt_report.xml',
        'data/mail_template_sale_payment_receipt.xml',
        'report/report_invoice.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'amore_print/static/src/**/*',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
}
