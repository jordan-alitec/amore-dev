# -*- coding: utf-8 -*-

{
    'name': 'Amore Force Logout',
    'version': '16.0.0.0.2',
    'category': 'Amore',
    'summary': 'Force logout all users at end of day',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'depends': [
        'base',
        'web',
    ],
    'data': [
        'data/ir_cron.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
