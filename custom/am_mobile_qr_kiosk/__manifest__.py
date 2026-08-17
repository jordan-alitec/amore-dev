# -*- coding: utf-8 -*-

{
    "name": "Amore Mobile QR Kiosk Bridge",
    "version": "16.0.1.0.1",
    "category": "Amore",
    "summary": "Redis-backed mobile QR token bridge for kiosk",
    "icon": "/am_mobile_qr_kiosk/description/icon.png",
    'images': ['am_mobile_qr_kiosk/static/description/icon.png'],
    "author": "Alitec Pte Ltd",
    "website": "www.alitec.sg",
    "depends": [
        "am_mobile_api",
        "am_fitness_kiosk",
    ],
    "data": [
        "views/res_config_settings_views.xml",
    ],
    "installable": True,
    "auto_install": False,
    "license": "LGPL-3",
}
