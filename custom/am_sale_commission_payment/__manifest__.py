# -*- coding: utf-8 -*-

{
    'name': 'Amore Commission Payment',
    'version': '16.0.0.0.0.3',
    'category': 'Amore',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'summary': 'Amore Fitness Base Module',
    'sequence': 0,
    'description': """Glue module for commission, package_commission, and payment. Also includes the sales receipt\n
    - Necessary to support in-house payment plan and conversion of package""",
    'depends' : ["am_sale_commission","am_sale_payment","am_package_conversion", "am_package_conversion_payment"],
    'data': [
        'views/sale.xml',
        'wizards/wiz_message_before_payment.xml',
        'views/sale_receipt_view_report.xml',
    ],
    'installable': True,
    'auto_install': True,
    'license': 'LGPL-3',
}
