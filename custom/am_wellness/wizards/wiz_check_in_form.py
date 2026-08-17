from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizCheckInForm(models.TransientModel):
    _name = 'wiz.check.in.form'
    _description = 'Wizard for Check In Form'

    partner_id = fields.Many2one('res.partner', string='Member', required=True)
    check_in_datetime = fields.Datetime(string='Check In Date/Time', default=fields.Datetime.now, required=True)

    nric = fields.Char('NRIC', readonly=True)
    nationality = fields.Char('Nationality', readonly=True)
    country_name = fields.Char('Country Name')
    citizenship_country_id = fields.Many2one('res.country', 'Country of Citizenship')

    injury_pregnant = fields.Boolean('Injury/Pregnant')
    injury_pregnant_details = fields.Text('Injury/Pregnant Details')

    allergies_skin_disease = fields.Boolean('Allergies/Skin Disease')
    allergies_skin_disease_details = fields.Text('Allergies/Skin Disease Details')

    heart_disease = fields.Boolean('Heart Disease')
    heart_disease_details = fields.Text('Heart Disease Details')

    diabetes = fields.Boolean('Diabetes')
    diabetes_details = fields.Text('Diabetes Details')

    high_blood_pressure = fields.Boolean('High Blood Pressure')
    high_blood_pressure_details = fields.Text('High Blood Pressure Details')

    running_nose_cough_asthma = fields.Boolean('Running Nose / Cough / Asthma / shortness of breath')
    running_nose_cough_asthma_details = fields.Text('Running Nose / Cough / Asthma / shortness of breath Details')

    visited_last_14_days = fields.Boolean('Visited any country in the last 14 days')
    last_visited_country_id = fields.Many2one('res.country', string='Last Visited Country')
    service_booking_id = fields.Many2one('service.booking', string='Service Booking')

    def action_submit(self):
        self.ensure_one()
        if not self.partner_id:
            raise UserError('Please select a member before submitting the form.')

        service_booking_id = self.service_booking_id

        service_booking_id._check_in_and_therapy_order()

        lst = ['nric', 'nationality', 'injury_pregnant', 'injury_pregnant_details',
               'allergies_skin_disease', 'allergies_skin_disease_details',
               'heart_disease', 'heart_disease_details', 'diabetes', 'diabetes_details',
               'high_blood_pressure', 'high_blood_pressure_details',
               'running_nose_cough_asthma', 'running_nose_cough_asthma_details',
               'visited_last_14_days', 'check_in_datetime']

        form_vals = [(field_name, self[field_name]) for field_name in lst]
        form_vals.append(('partner_id', self.partner_id.id))
        form_vals.append(('service_booking_id', self.service_booking_id.id))
        form_vals.append(('last_visited_country_id', self.last_visited_country_id.id if self.last_visited_country_id else False))
        form_vals.append(('citizenship_country_id', self.citizenship_country_id.id if self.citizenship_country_id else False))
        form_vals.append(('state', 'checked_in'))
        form_vals = dict(form_vals)

        self.env['wellness.in.form'].create(form_vals)

        # if self.country_name:
        #     self.partner_id.country_name = self.country_name
        if self.citizenship_country_id:
            self.partner_id.citizenship_country_id = self.citizenship_country_id
        return
