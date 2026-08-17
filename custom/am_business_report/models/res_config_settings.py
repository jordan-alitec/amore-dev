# -*- coding: utf-8 -*-

from odoo import fields, models, api
from odoo.exceptions import ValidationError


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    class_attendance_attention_type = fields.Selection(
        [('percentage', 'Percentage'), ('amount', 'Fixed Amount')],
        string='Attention Level Type',
        config_parameter='am_business_report.class_attendance_attention_type',
        default='percentage',
        help='Set attention level as percentage of class limit or fixed amount'
    )

    class_attendance_attention_value = fields.Float(
        string='Attention Level Value',
        config_parameter='am_business_report.class_attendance_attention_value',
        default=10.0,
        digits=(16, 2),
        help='If type is Percentage: value between 0-100. If type is Amount: fixed number of attendees (0 or more).'
    )

    @api.constrains('class_attendance_attention_value')
    def _check_attention_value(self):
        for record in self:
            if record.class_attendance_attention_value < 0:
                raise ValidationError('Attention Level Value cannot be negative.')
            if record.class_attendance_attention_type == 'percentage' and record.class_attendance_attention_value > 100:
                raise ValidationError('Percentage value cannot exceed 100.')

    lateness_threshold_minutes = fields.Integer(
        string='Lateness Threshold (minutes)',
        config_parameter='am_instructor_fee_report.lateness_threshold_minutes',
        default=10,
        help='If instructor check-in is later than start time + this threshold, it is considered late.'
    )

    full_attendance_extra_amount = fields.Float(
        string='On-Time Full Attendance Extra',
        config_parameter='am_instructor_fee_report.full_attendance_extra_amount',
        default=5.0,
        digits=(16, 2),
        help='Added to base fee for on-time sessions with perfect attendance, and deducted for late sessions.'
    )

    duration_extra_threshold_minutes = fields.Integer(
        string='Duration Extra Threshold (minutes)',
        config_parameter='am_instructor_fee_report.duration_extra_threshold_minutes',
        default=60,
        help='If session duration is greater than this threshold, a flat duration extra is added.'
    )

    duration_extra_amount = fields.Float(
        string='>Duration Extra Amount',
        config_parameter='am_instructor_fee_report.duration_extra_amount',
        default=15.0,
        digits=(16, 2),
        help='Flat amount added when session duration is greater than Duration Extra Threshold.'
    )

    @api.constrains(
        'lateness_threshold_minutes',
        'full_attendance_extra_amount',
        'duration_extra_threshold_minutes',
        'duration_extra_amount',
    )
    def _check_instructor_fee_report_settings(self):
        for record in self:
            if record.lateness_threshold_minutes < 0:
                raise ValidationError('Lateness Threshold (minutes) cannot be negative.')
            if record.full_attendance_extra_amount < 0:
                raise ValidationError('On-Time Full Attendance Extra cannot be negative.')
            if record.duration_extra_threshold_minutes < 0:
                raise ValidationError('Duration Extra Threshold (minutes) cannot be negative.')
            if record.duration_extra_amount < 0:
                raise ValidationError('>Duration Extra Amount cannot be negative.')

    def get_values(self):
        """Override to properly read 0 values for attention_value"""
        res = super(ResConfigSettings, self).get_values()
        # Explicitly handle 0 value (config_parameter might return False for 0)
        attention_value_param = self.env['ir.config_parameter'].sudo().get_param(
            'am_business_report.class_attendance_attention_value', '10.0'
        )
        if attention_value_param is not None:
            try:
                res['class_attendance_attention_value'] = float(attention_value_param)
            except (ValueError, TypeError):
                res['class_attendance_attention_value'] = 10.0

        icp = self.env['ir.config_parameter'].sudo()

        lateness_param = icp.get_param('am_instructor_fee_report.lateness_threshold_minutes', '10')
        res['lateness_threshold_minutes'] = int(lateness_param) if lateness_param is not None else 10

        full_extra_param = icp.get_param('am_instructor_fee_report.full_attendance_extra_amount', '5.0')
        try:
            res['full_attendance_extra_amount'] = float(full_extra_param) if full_extra_param is not None else 5.0
        except (ValueError, TypeError):
            res['full_attendance_extra_amount'] = 5.0

        duration_threshold_param = icp.get_param('am_instructor_fee_report.duration_extra_threshold_minutes', '60')
        res['duration_extra_threshold_minutes'] = int(duration_threshold_param) if duration_threshold_param is not None else 60

        duration_extra_param = icp.get_param('am_instructor_fee_report.duration_extra_amount', '15.0')
        try:
            res['duration_extra_amount'] = float(duration_extra_param) if duration_extra_param is not None else 15.0
        except (ValueError, TypeError):
            res['duration_extra_amount'] = 15.0
        return res

    def set_values(self):
        """Override to explicitly save 0 values for attention_value"""
        super(ResConfigSettings, self).set_values()
        # Explicitly save 0 value if set (config_parameter might skip falsy values)
        # Check if value is exactly 0 (using == to handle both 0 and 0.0)
        if self.class_attendance_attention_value == 0:
            self.env['ir.config_parameter'].sudo().set_param(
                'am_business_report.class_attendance_attention_value',
                '0.0'
            )

        icp = self.env['ir.config_parameter'].sudo()
        if self.full_attendance_extra_amount == 0:
            icp.set_param('am_instructor_fee_report.full_attendance_extra_amount', '0.0')
        if self.duration_extra_amount == 0:
            icp.set_param('am_instructor_fee_report.duration_extra_amount', '0.0')

