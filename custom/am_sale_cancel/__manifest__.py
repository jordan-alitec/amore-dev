# -*- coding: utf-8 -*-

{
    'name': 'Amore Sale Cancel',
    'version': '16.0.0.0.0.3',
    'category': 'Amore',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'summary': 'Amore Cancel Sales Order',
    'sequence': 0,
    'description': """Add finer control on the cancellation of sales orders""",
    'depends' : ["am_package_conversion", "am_sale_payment"],
    'data': [
        'security/ir.model.access.csv',
        'wizard/wiz_cancel_confirm.xml',
        'views/sale.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
