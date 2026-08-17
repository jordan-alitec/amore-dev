# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

{
    'name': 'Preview Binary Attachment',
    'version': '16.0.1.0.0',
    'category': 'Tools',
    'author': 'Win DX JSC',
    'company': 'Win DX JSC',
    'maintainer': 'Win DX JSC',
    'price': 6.99,
    'currency': 'USD',
    'sequence': 110,
    'summary': 'Preview Binary Attachment (PDF, Image, Video)',
    'description': """
        Binary Field Attachment Preview: PDF, Image, Video...
    """,
    'website': 'https://windx.com.vn',
    'support': 'windxcontact@gmail.com',
    'depends': ['web'],
    'data': [
    ],
    'installable': True,
    'application': True,
    'assets': {
        'web.assets_backend': [
            'binary_attachment_preview/static/src/**/*',
        ],
    },
    'images': ['static/description/banner.png'],
    'license': 'LGPL-3',
}
