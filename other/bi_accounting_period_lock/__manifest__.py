# -*- coding: utf-8 -*-
# Part of BrowseInfo. See LICENSE file for full copyright and licensing details.

{
    'name': 'Accounting Period Lock - Community Edition',
    'version': '16.0.0.1',
    'category': 'Accounting',
    'summary': 'Account Period lock account entry lock journal entry lock accounting periods lock invoice period lock invoicing period lock invoice entry lock period on accounting lock periods on account fiscal year period lock fiscal year periods lock account fiscal year',
    'description': """
	This odoo app helps the user to create accounting periods for selected dates and invoice journals, User can lock and unlock accounting periods. When the accounting period is locked user can not save or confirm the invoice for the selected journal between the period lock date range. Users with "Accounting Period Lock Super User" access rights can save and confirm the invoice for locked accounting periods, User can also reset to draft acounting periods.
    """,
    'author': 'BROWSEINFO',
    'website': 'https://www.browseinfo.com/demo-request?app=bi_accounting_period_lock&version=16&edition=Community',
    'price': 35,
    'currency': "EUR",
    'depends': ['base','account'],
    'data': [
        'security/ir.model.access.csv',
        'security/period_lock_group.xml',
        'data/period_lock_data_views.xml',
        'views/period_lock_views.xml',
    ],
    'license' : 'OPL-1',
    'installable': True,
    'auto_install': False,
    'live_test_url':'https://www.browseinfo.com/demo-request?app=bi_accounting_period_lock&version=16&edition=Community',
    'images':["static/description/Banner.gif"],
}
