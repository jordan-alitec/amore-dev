# -*- coding: utf-8 -*-

{
    'name': 'Amore',
    'version': '16.0.1.0.0',
    'category': 'Alitec',
    'author': 'ALITEC PTE. LTD.',
    'website': 'www.alitec.sg',
    'summary': 'Amore Fitness POS',
    'sequence': 0,
    'description': """TODO fill in description""",
    'depends' : ["sale_management", "contacts"],
    'data': [
        'security/ir.model.access.csv',
        'views/sale_order_line_inherit_views.xml',
        'views/contact_inherit_views.xml',
        'views/product_inherit_views.xml'
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
