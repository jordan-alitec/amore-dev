# -*- coding: utf-8 -*-

{
    'name': 'Amore Sale UI',
    'version': '16.0.0.0.0.2',
    'category': 'Alitec',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'summary': 'Amore User Interface for POS Module',
    'sequence': 0,
    'description': """POS for Amore""",
    'depends' : ["am_sale_cancel", "account", "am_loyalty", "am_operation_session", "am_sale_discount", "am_locker", "am_sale_referral", "am_sale_commission", "website"],
    'data': [
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'wizard/wiz_print_receipt_view.xml',
        'views/sale_order_views.xml',
        'views/menus.xml',
        'views/session_closing.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'am_sale_ui/static/src/css/sale_order.css',
            'am_sale_ui/static/src/js/pos_panel_widget.js',
            'am_sale_ui/static/src/xml/pos_panel_widget.xml',
        ],
    },
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
