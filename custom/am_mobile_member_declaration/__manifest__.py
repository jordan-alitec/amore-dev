# -*- coding: utf-8 -*-
{
    'name': 'Amore Mobile Member Declaration',
    'version': '16.0.1.0.1',
    'category': 'Amore',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'summary': 'Generate declaration signing links for members without portal accounts',
    'sequence': 0,
    'depends': ['am_partner_ui', 'am_operation', 'am_mobile_apps'],
    'data': [
        'views/res_config_settings_views.xml',
        'views/partner_view.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
