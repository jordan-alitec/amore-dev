# -*- coding: utf-8 -*-

{
    'name': 'Amore Personal Trainer',
    'version': '16.0.0.0.0.11',
    'category': 'Alitec',
    'author': 'Alitec Pte Ltd',
    'website': 'www.alitec.sg',
    'summary': 'Personal Trainer Module',
    'sequence': 0,
    'description': """Fitness Module""",
    'depends' : ["web", "am_master", "am_operation",'web_calendar_slot_duration'],
    'data': [
        'security/ir.model.access.csv',
        'security/ir.rule.xml',
        'views/root_menu.xml',
        'views/personal_trainer.xml',
        'views/trainer_package.xml',
        'views/trainer_booking_view.xml',
        'views/product_template.xml',

    #     Wizard
        'wizards/wiz_add_pt_timeslot.xml',
        'wizards/wiz_trainer_attendance_registration.xml',
        'wizards/wiz_booking_authentication.xml',
        'wizards/wiz_edit_authentication.xml',

    #     Cron job
        'data/cron_job.xml'
    ],
    'assets': {
        'web.assets_backend': [
            'am_personal_trainer/static/src/js/*.js',
            'am_personal_trainer/static/src/css/*.css',
            'am_personal_trainer/static/src/xml/*.xml',
        ],
    },
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
