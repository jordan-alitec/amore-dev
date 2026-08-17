# -*- coding: utf-8 -*-

{
    'name': 'Amore Wellness Discount',
    'version': '16.0.0.0.0.1',
    'category': 'Amore',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'summary': 'Discount/birthday with Wellness Module',
    'sequence': 0,
    'description': """wellness Module and Package Anniversary Discount""",
    'depends' : ["am_wellness", "am_sale_discount"],
    'data': [
        'security/ir.model.access.csv',
        'views/therapy_order.xml',
        'views/year_benefit_category.xml',
        'views/product_activity.xml',
        'views/package_usage.xml',
        'views/credit_package.xml',
        'wizards/wiz_service_therapy_package_select.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
