# -*- coding: utf-8 -*-

{
    'name': 'Amore Payment',
    'version': '16.0.0.0.0.8',
    'category': 'Alitec',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'summary': 'Amore Fitness Payment Module',
    'sequence': 0,
    'description': """Payment on sales order""",
    'depends' : ["am_operation", "am_sale_discount", "am_loyalty"],
    'assets': {
        'web.assets_backend': [
            'am_sale_payment/static/src/scss/journal_amore_configuration.scss',
        ],
    },
    'data': [
        'security/ir.model.access.csv',
        'views/sale_order.xml',
        'views/res_config_setting.xml',
        'views/account_journal.xml',              # disable in development machine, enable in cloud (production)
        'views/journal_payment_category.xml',
        'views/bank_installment_config.xml',
        'views/company.xml',
        'views/in_house_plan.xml',
        'views/res_partner.xml',
        'views/account_move.xml',
        'views/account_payment.xml',
        'views/customer_deposit_views.xml',
        'wizards/wiz_apply_deposit.xml',
        'wizards/wiz_pay_deposit.xml',
        'wizards/wiz_sale_payment.xml',
        'wizards/wiz_invoice_payment.xml',
        'wizards/wiz_unpaid_invoice.xml',
        'wizards/wiz_journal_create_companies.xml',
        'wizards/wiz_interco_config.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
