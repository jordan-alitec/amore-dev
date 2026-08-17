# -*- coding: utf-8 -*-

{
    'name': 'Amore Package Conversion Payment',
    'version': '16.0.0.0.0.1',
    'category': 'Amore',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'summary': 'Amore Package Conversion - Payment',
    'sequence': 0,
    'description': """Glue module for am_package_conversion and am_sale_payment""",
    'depends' : ["am_package_conversion", "am_sale_payment"],
    'data': [
        'security/ir.model.access.csv',
        'data/ir_config_parameter.xml',
        'views/account_move.xml',
        'wizards/wiz_sale_payment.xml',
        'wizards/wiz_conversion_utilization_warning.xml',
    ],
    'installable': True,
    'auto_install': True,
    'license': 'LGPL-3',
}
