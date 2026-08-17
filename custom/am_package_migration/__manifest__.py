# -*- coding: utf-8 -*-

{
    'name': 'Amore Package Migration',
    'version': '16.0.0.0.0.1',
    'category': 'Amore',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'summary': 'Amore Package Migration',
    'sequence': 0,
    'description': """To be used for data migration only""",
    'depends' : ["am_operation"],
    'data': [
        'views/service_package.xml',
        'views/credit_package.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
