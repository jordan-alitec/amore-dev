# -*- coding: utf-8 -*-
{
    'name': 'Auth IP Mapping',
    'version': '16.0.1.0.0',
    'category': 'Amore',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'summary': 'Force a specific Odoo user based on client IP address',
    'depends': ['base'],
    'data': [
        'security/ir.model.access.csv',
        'views/auth_ip_mapping_views.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
