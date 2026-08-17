# -*- coding: utf-8 -*-

{
    'name': 'Amore Combined View for Bookings (Wellness, Fitness, PT)',
    'version': '16.0.0.0.0.0',
    'category': 'Amore',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'summary': 'Add a button in contact form to view all bookings',
    'sequence': 0,
    'description': """Add a button in contact form to view all bookings""",
    'depends' : ["am_operation", "am_wellness", "am_fitness", "am_personal_trainer"],
    'data': [
        'security/ir.model.access.csv',
        'views/res_partner.xml',
        'views/combined_booking_view.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
