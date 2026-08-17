from odoo import fields, models


class SpecificReceiptNote(models.Model):
    _name = 'specific.receipt.note'
    _description = 'Specific Receipt Note'

    sequence = fields.Integer(string='Sequence', default=10)
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
    )
    division = fields.Selection([
        ('wellness', 'Wellness'),
        ('fitness', 'Fitness'),
        ('pt', 'Personal Trainer'),
    ], string='Division')
    note = fields.Text(string='Note')
