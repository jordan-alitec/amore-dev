# -*- coding: utf-8 -*-

{
    'name': 'Amore Fitness - Demo Data',
    'version': '16.0.0.0.0.1',
    'category': 'Amore',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'summary': 'Demo Data',
    'sequence': 0,
    'description': """Demo data Module""",
    'depends' : ["am_master", "am_operation", "am_wellness"],
    'data': [
        'data/product.activity.type.csv',
        'data/product.activity.csv',
        'data/product.template.csv',
        'data2/product.activity.csv'
    ],
    'installable': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
