# -*- coding: utf-8 -*-

{
    'name': 'Amore Gift and Voucher',
    'version': '16.0.0.0.0.1',
    'category': 'Amore',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'summary': 'Amore Fitness Gift and Voucher Management',
    'sequence': 0,
    'description': """Gift and voucher management""",
    'depends' : ["am_master", "am_operation", "am_wellness"],
    'data': [
        'security/ir.model.access.csv',
        'views/amore_voucher.xml',
        'views/package.xml',
        'wizards/wiz_create_gift.xml',
    ],
    'installable': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
