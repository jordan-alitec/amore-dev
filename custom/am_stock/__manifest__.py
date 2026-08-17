{
    'name': 'Amore Stock',
    'version': '16.0.1.0.0',
    'category': 'Amore',
    'summary': 'Custom stock management for Amore',
    'author': 'Alitec Pte Ltd',
    'depends': [
        'stock',
        'stock_inventory',
    ],
    'data': [
        'report/stock_inventory_report_action.xml',
        'report/stock_inventory_report_template.xml',
        'report/stock_list_report.xml',
        'views/product_template_views.xml',
    ],
    'installable': True,
    'auto_install': False,
    'application': False,
}
