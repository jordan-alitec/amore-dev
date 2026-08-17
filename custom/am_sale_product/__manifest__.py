{
    'name': 'Amore Sale Product',
    'version': '16.0.1.0.0',
    'category': 'Amore',
    'author': 'Alitec Pte Ltd',
    'summary': 'Product sale delivery notifications',
    'depends': ['sale_stock', 'mail'],
    'data': [
        'data/mail_template_stock_picking.xml',
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
