# -*- coding: utf-8 -*-

{
    'name': 'Amore Bill discount, free product and line discount',
    'version': '16.0.0.0.0.3',
    'category': 'Amore',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'summary': 'Amore Price and Promo',
    'sequence': 0,
    'description': """Price and Promo""",
    'depends' : ["am_operation"],
    'data': [
        'security/ir.model.access.csv',
        'views/sale_discount_order_rule.xml',
        'views/sale_discount_category_rule.xml',
        'views/sale_discount_item_rule.xml',
        'views/sale.xml',
        'views/product_foc.xml',
        'views/product_foc_rule.xml',
        'views/package_usage.xml',
        'wizards/ir.model.access.csv',
        'wizards/wiz_item_discount.xml',
        'wizards/wiz_order_discount.xml',
        'wizards/wiz_category_discount.xml',
        'wizards/wiz_select_foc.xml',
        'wizards/wiz_sale_package.xml',         # Add birthday package
        'views/res_config_setting.xml',
        'views/voucher_lines.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'am_sale_discount/static/src/**/*',
        ],
    },
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
