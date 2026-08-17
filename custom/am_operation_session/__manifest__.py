{
    'name': 'Amore Operation Session',
    'version': '1.2',
    'category': 'Amore',
    'summary': 'Amore Operation Session',
    'description': """
        This module adds session tracking for sales operations.
    """,
    'author': 'Alitec Pte Ltd',
    'depends': ['am_operation', 'am_sale_payment', 'am_sale_discount'],
    'data': [
        'security/ir.model.access.csv',
        'data/cron.xml',
        'security/security_rule.xml',
        'views/sale_session_views.xml',
        'views/res_users_views.xml',
        'views/payment_views.xml',
        'wizard/wiz_change_journal_views.xml',
        'wizard/wiz_daily_free_item_views.xml',
        'wizard/wiz_discount_voucher_views.xml',
        'report/report_discount_voucher_action.xml',
        'report/report_discount_voucher_template.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
