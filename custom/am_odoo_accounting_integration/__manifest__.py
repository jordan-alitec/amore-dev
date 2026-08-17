# -*- coding: utf-8 -*-

{
    'name': 'Amore Odoo Accounting Integration',
    'version': '16.0.0.0.0.1',
    'category': 'Amore',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'summary': 'Amore Odoo accounting integration',
    'sequence': 0,
    'description': """Set of modules integrate with odoo accounting""",
    'depends' : ["am_master", "am_operation", "am_loyalty", "am_sale_discount", "am_sale_payment"],
    'data': [
    ],
    'installable': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
