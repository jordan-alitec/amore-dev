# -*- coding: utf-8 -*-

{
    'name': 'Amore Customer Portal',
    'version': '16.0.0.0.0.1',
    'category': 'Amore',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'summary': 'Amore Customer Portal',
    'sequence': 0,
    'description': """Amore Customer Portal extends the portal by adding custom models, enhanced views, and personalized customer information access and management features.""",
    'depends' : ["portal", "base", "website", "am_fitness", "am_operation", "web"],
    'data': [
        'security/portal_booking_rules.xml',
        'security/ir.model.access.csv',
        'views/portal_my_details_inherit.xml',
        'views/portal_home_inherit.xml',
        'views/portal_template.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
