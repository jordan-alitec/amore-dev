from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)

READONLY_FIELD_STATES = {
    state: [('readonly', True)]
    for state in ['checked_in', 'checked_out']
}


class WellnessInForm(models.Model):
    _name = 'wellness.in.form'
    _description = 'Wellness Check In Form'
    _order ='check_in_datetime desc,id'

    partner_id = fields.Many2one('res.partner', string='Member', states=READONLY_FIELD_STATES, required=True)
    check_in_datetime = fields.Datetime(string='Check In Date/Time', default=fields.Datetime.now,
                                        states=READONLY_FIELD_STATES)
    check_out_datetime = fields.Datetime(string='Check Out Date/Time', states=READONLY_FIELD_STATES)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('checked_in', 'Checked In'),
        ('checked_out', 'Checked Out')
    ], string='Status', default='draft')

    nric = fields.Char('NRIC', readonly=True)
    nationality = fields.Char('Nationality', readonly=True)
    country_name = fields.Char('Country Name', states=READONLY_FIELD_STATES)    # Deprecated - to be removed
    citizenship_country_id = fields.Many2one('res.country', string='Citizenship Country', readonly=True)

    injury_pregnant = fields.Boolean('Injury/Pregnant', states=READONLY_FIELD_STATES)
    injury_pregnant_details = fields.Text('Injury/Pregnant Details', states=READONLY_FIELD_STATES)

    allergies_skin_disease = fields.Boolean('Allergies/Skin Disease', states=READONLY_FIELD_STATES)
    allergies_skin_disease_details = fields.Text('Allergies/Skin Disease Details', states=READONLY_FIELD_STATES)

    heart_disease = fields.Boolean('Heart Disease', states=READONLY_FIELD_STATES)
    heart_disease_details = fields.Text('Heart Disease Details', states=READONLY_FIELD_STATES)

    diabetes = fields.Boolean('Diabetes', states=READONLY_FIELD_STATES)
    diabetes_details = fields.Text('Diabetes Details', states=READONLY_FIELD_STATES)

    high_blood_pressure = fields.Boolean('High Blood Pressure', states=READONLY_FIELD_STATES)
    high_blood_pressure_details = fields.Text('High Blood Pressure Details', states=READONLY_FIELD_STATES)

    running_nose_cough_asthma = fields.Boolean('Running Nose/Cough/Asthma/shortness of breath', states=READONLY_FIELD_STATES)
    running_nose_cough_asthma_details = fields.Text('Running Nose/Cough/Asthma/shortness of breath Details', states=READONLY_FIELD_STATES)

    visited_last_14_days = fields.Boolean('Visited any country in the last 14 days', states=READONLY_FIELD_STATES)
    last_visited_country_id = fields.Many2one('res.country', string='Last Visited Country', states=READONLY_FIELD_STATES)
    service_booking_id = fields.Many2one('service.booking', string='Service Booking')

    has_detail = fields.Boolean('Has Details', compute='_compute_has_detail', store=True)

    @api.depends('injury_pregnant', 'allergies_skin_disease', 'heart_disease',
                 'diabetes', 'high_blood_pressure', 'running_nose_cough_asthma')
    def _compute_has_detail(self):
        for record in self:
            record.has_detail = any([
                record.injury_pregnant,
                record.allergies_skin_disease,
                record.heart_disease,
                record.diabetes,
                record.high_blood_pressure,
                record.running_nose_cough_asthma
            ])
