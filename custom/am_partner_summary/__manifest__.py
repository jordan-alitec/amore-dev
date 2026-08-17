{
    'name': 'Amore Partner Summary',
    'version': '16.0.0.1',
    'summary': 'Module for managing partner summaries',
    'description': 'This module provides features to manage partner summaries in the AMORE system.',
    'author': 'Alitec Pte Ltd',
    'category': 'Amore',
    'depends': ['am_operation', 'am_sale_payment', 'am_wellness'],
    'data': [
        'security/ir.model.access.csv',
        'wizards/wiz_sale_summary.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
