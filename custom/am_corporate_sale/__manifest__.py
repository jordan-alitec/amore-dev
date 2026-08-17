# -*- coding: utf-8 -*-

{
    'name': 'Amore Corporate Sale',
    'version': '16.0.0.0.0.1',
    'category': 'Amore',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'summary': 'Amore Corporate Sale',
    'sequence': 0,
    'description': """Add an interface to create a corporate sale order, and allow a user in a branch office to convert it, into a member package""",
    'depends' : ["am_master", "am_operation"],
    'data': [
        'security/user_groups.xml',
        'security/ir.model.access.csv',
        'views/menu.xml',
        'views/corporate_sale.xml',
        'wizards/wiz_convert_corporate_sale.xml',
        'wizards/ir.model.access.csv',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
