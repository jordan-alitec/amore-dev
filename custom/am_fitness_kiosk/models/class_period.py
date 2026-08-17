from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
from datetime import datetime
import logging

_logger = logging.getLogger(__name__)
sg_tz = 8

class ClassPeriod(models.Model):
    _name = 'class.period'
    _description = 'Class Periods for the Kiosk'
    _order = 'start_time'

    name = fields.Char(string='Name', required=True)
    start_time = fields.Float(string='Start Time', required=True)
    end_time = fields.Float(string='End Time', required=True)

    @api.model
    def now_period(self):
        """return the start_datetime and end_datetime for the current time,
        return -1, -1 if no period is found"""

        now_utc = fields.Datetime.now()
        hr = now_utc.hour
        min = now_utc.minute

        # Convert to Singapore time (UTC+8) using a normalized 24-hour format
        current_time = (hr + min / 60 + sg_tz) % 24
        domain = [('start_time', '<=', current_time), ('end_time', '>=', current_time)]
        current_period_id = self.search(domain, limit=1)
        if not current_period_id:
            return -1, -1

        start_time = current_period_id.start_time
        end_time = current_period_id.end_time
       

        start_hr = int(start_time)
        start_min = int((start_time - start_hr) * 60)
        end_hr = int(end_time)
        end_min = int((end_time - end_hr) * 60)

        start_datetime = now_utc.replace(hour=(start_hr - sg_tz) % 24, minute=start_min, second=0, microsecond=0)
        end_datetime = now_utc.replace(hour=(end_hr - sg_tz) % 24, minute=end_min, second=0, microsecond=0)

        if end_hr < start_hr:
            end_datetime = end_datetime + timedelta(days=1)

        return start_datetime, end_datetime
