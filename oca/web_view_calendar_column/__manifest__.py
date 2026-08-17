{
    'name': 'Web View Calendar Column V16',
    'summary': """
        Allow to define columns on calendars""",
    'version': '16.0.0.0.05',

    'description': """Pass the parameters such as {'column': 'user_id','hour_start':'8','hour_end':'22'} in context value of the action for calendar view , 
    
                    in which the column will be taken as resource for the vertical columns and the hour_start and hour_end will be limiting the business hours
                    
                    in the day scale view of the respective calendar (hour_start and hour_end will be in 24h format).""",

    'license': 'AGPL-3',
    'author': 'Alitec Pte Ltd',
    'website': 'http://www.alitec.sg',
    'depends': [
        'base'
    ],
    'data': [

    ],
    'assets': {
        'web.assets_backend': [
            'web_view_calendar_column/static/src/scss/calendar_renderer.scss',
            'web_view_calendar_column/static/src/js/calendar_model.js',
            'web_view_calendar_column/static/src/js/calendar_common_renderer.js',
            'web_view_calendar_column/static/src/js/hooks.js',
        ],
    },
}
