# -*- coding: utf-8 -*-

{
    "name": "Amore Mobile Notification",
    "version": "16.0.1.0.0",
    "category": "Amore",
    "summary": "Centralized mobile notification templates and async delivery to external mobile apps",
    "description": """
        Manage configurable mobile notification templates and send them asynchronously
        to an external mobile application API.
    """,
    "author": "Alitec Pte Ltd",
    "website": "www.alitec.sg",
    "depends": [
        "base",
        "am_master",
        "am_operation",
        "am_fitness",
        "am_mobile_apps",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/notification_config_views.xml",
        "views/notification_template_views.xml",
        "views/notification_queue_views.xml",
        "data/notification_cron.xml",
        "data/notification_templates.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
    "license": "LGPL-3",
}
