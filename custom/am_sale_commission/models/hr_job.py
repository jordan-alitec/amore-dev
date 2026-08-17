from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging
_logger = logging.getLogger(__name__)


class HrJob(models.Model):
    _inherit = 'hr.job'

    # redeclare fields to add help text
    is_therapist    = fields.Boolean(help='Check this box if the job is for a therapist')
    is_consultant   = fields.Boolean(help='Check this box if the job is for a consultant')
    is_body_therapist = fields.Boolean(help='Check this box if the job is for a body therapist')

    is_senior = fields.Boolean('Is Senior (Therapist/Body Therapist)')

    additional_commission_therapist = fields.Float('Additional Commission (Therapist)', default=0.0, help='This is the additional commission for therapists when the branch target is met')

    therapist_referral_range_ids = fields.One2many(
        'hr.referral.range', 'job_id', string='Therapist Commission Ranges',
        help='Commission ranges for therapists based on the job')


class HrReferralRange(models.Model):
    _name = 'hr.referral.range'
    _description = 'Referral Range for therapist jobs'

    job_id = fields.Many2one('hr.job', string='Job', required=True, help='The job for which this referral range applies', ondelete='cascade')
    sequence = fields.Integer('Sequence', default=10, help='The sequence order of this referral range')
    min_amount = fields.Float('Minimum Amount', help='The minimum amount for this referral range')
    max_amount = fields.Float('Maximum Amount', help='The maximum amount for this referral range')
    commission_percent = fields.Float('Commission Percent', help='The commission percentage for this referral range')

