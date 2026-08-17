# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from datetime import timedelta
import logging

_logger = logging.getLogger(__name__)


class PublicHoliday(models.Model):
    _name = 'public.holiday'
    _description = 'Public Holiday'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc'
    _rec_name = 'name'

    name = fields.Char('Holiday Name', required=True, tracking=True)
    date = fields.Date('Date', required=True, tracking=True)
    description = fields.Text('Description')
    company_id = fields.Many2one('res.company', 'Company', default=lambda self: self.env.company, required=True)
    active = fields.Boolean('Active', default=True, tracking=True)
    
    # Holiday operating hours
    is_closed_full_day = fields.Boolean('Closed Full Day', default=False, tracking=True,
                                        help='If enabled, the company is closed the entire day.')
    open_from = fields.Float('Open From', digits=(16, 2),
                             help='Opening time in 24-hour format. Example: 9.5 for 09:30.')
    open_to = fields.Float('Open To', digits=(16, 2),
                           help='Closing time in 24-hour format. Example: 18.0 for 18:00.')
    
    # Computed fields
    year = fields.Integer('Year', compute='_compute_year', store=True)
    month = fields.Selection([
        ('1', 'January'), ('2', 'February'), ('3', 'March'), ('4', 'April'),
        ('5', 'May'), ('6', 'June'), ('7', 'July'), ('8', 'August'),
        ('9', 'September'), ('10', 'October'), ('11', 'November'), ('12', 'December')
    ], string='Month', compute='_compute_month', store=True)
    
    
    @api.depends('date')
    def _compute_year(self):
        for record in self:
            if record.date:
                record.year = record.date.year
            else:
                record.year = False
    
    @api.depends('date')
    def _compute_month(self):
        for record in self:
            if record.date:
                record.month = str(record.date.month)
            else:
                record.month = False

    @api.constrains('is_closed_full_day', 'open_from', 'open_to')
    def _check_holiday_hours(self):
        for record in self:
            # If not closed full day, require valid custom hours
            if not record.is_closed_full_day:
                if record.open_from is None or record.open_to is None:
                    raise ValidationError(_('Please set both "Open From" and "Open To" when not closed full day.'))
                if record.open_from < 0.0 or record.open_from > 24.0 or record.open_to < 0.0 or record.open_to > 24.0:
                    raise ValidationError(_('Operating hours must be within 0:00 and 24:00.'))
                if record.open_from >= record.open_to:
                    raise ValidationError(_('"Open From" must be earlier than "Open To".'))

    @api.model
    def is_holiday(self, date, company_id=None):
        """
        Check if a given date is a public holiday for a company.
        For backward compatibility, this returns True only if the holiday is a full-day closure.
        """
        if not date:
            return False
            
        if not company_id:
            company_id = self.env.company.id
            
        domain = [
            ('date', '=', date),
            ('company_id', '=', company_id),
            ('active', '=', True)
        ]
        
        holiday = self.search(domain, limit=1)
        return bool(holiday and holiday.is_closed_full_day)

    @api.model
    def get_holiday(self, date, company_id=None):
        """Return the holiday record for a date/company if present, else False."""
        if not date:
            return False
        if not company_id:
            company_id = self.env.company.id

        return self.search([
            ('date', '=', date),
            ('company_id', '=', company_id),
            ('active', '=', True)
        ], limit=1)

    @api.model
    def get_operating_window(self, date, company_id=None):
        """
        Return operating window override for the given date/company.
        - If closed full day: returns (True, None, None)
        - If has custom hours: returns (False, open_from, open_to)
        - If no holiday: returns (False, None, None)
        Times are floats in 24-hour format.
        open_to is inclusive for 30 extra minutes (open_to + 0.5).
        """
        holiday = self.get_holiday(date, company_id)
        if not holiday:
            return False, None, None
        if holiday.is_closed_full_day:
            return True, None, None
        # Add 30 minutes to open_to
        open_from = holiday.open_from
        # If open_to is None for whatever reason (should not happen), handle gracefully
        open_to = holiday.open_to - 0.5 if holiday.open_to is not None else None
        return False, open_from, open_to


    @api.model
    def get_holidays_in_range(self, start_date, end_date, company_id=None):
        """
        Get all holidays within a date range for a company
        
        :param start_date: Start date (date object)
        :param end_date: End date (date object)
        :param company_id: Company ID (optional, defaults to current company)
        :return: Recordset of holidays in the range
        """
        if not start_date or not end_date:
            return self.env['public.holiday']
            
        if not company_id:
            company_id = self.env.company.id
            
        domain = [
            ('date', '>=', start_date),
            ('date', '<=', end_date),
            ('company_id', '=', company_id),
            ('active', '=', True)
        ]
        
        return self.search(domain)

    def copy(self, default=None):
        """Override copy to prevent duplicate holidays"""
        default = default or {}
        if 'name' not in default:
            default['name'] = _('%s (Copy)') % self.name
        return super(PublicHoliday, self).copy(default)
