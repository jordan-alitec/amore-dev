# -*- coding: utf-8 -*-

{
    'name': 'Amore Customer Voice',
    'version': '16.0.1.0.0',
    'category': 'Amore',
    'summary': 'Customer Voice / Feedback Management for Amore',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'depends': ['am_master', 'mail'],
    'data': [
        'security/ir.model.access.csv',
        'views/am_customer_voice_view.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
