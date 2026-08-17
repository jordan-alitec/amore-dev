# -*- coding: utf-8 -*-

import ast
import logging

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class MemberSegment(models.Model):
    _name = 'member.segment'
    _description = 'Member Segment'
    _order = 'sequence, name'

    name = fields.Char('Segment Name', required=True, translate=True)
    description = fields.Text('Description', help='Optional description of who belongs to this segment.')
    domain = fields.Text(
        string='Filter',
        default='[]',
        required=True,
        help='Domain filter applied on Contacts (res.partner). Example: [(\'is_member\', \'=\', True), (\'branch_code\', \'=\', \'NMC\')]'
    )
    sequence = fields.Integer('Sequence', default=10)
    active = fields.Boolean('Active', default=True)

    partner_count = fields.Integer(
        string='Members',
        compute='_compute_partner_count',
        help='Number of contacts matching this segment filter.'
    )

    @api.depends('domain')
    def _compute_partner_count(self):
        Partner = self.env['res.partner']
        for rec in self:
            try:
                domain = rec._get_domain()
                rec.partner_count = Partner.search_count(domain)
            except Exception:
                rec.partner_count = 0

    def _get_domain(self):
        """Parse and return the segment domain as a list (safe eval)."""
        self.ensure_one()
        if not self.domain or self.domain.strip() == '':
            return []
        try:
            domain = ast.literal_eval(self.domain)
            if not isinstance(domain, list):
                raise ValidationError(_('Domain must be a list of conditions.'))
            return domain
        except (ValueError, SyntaxError) as e:
            _logger.warning('Invalid domain on member.segment %s: %s', self.name, e)
            raise ValidationError(
                _('Invalid filter domain. Use a valid domain, e.g. [(\'is_member\', \'=\', True)].')
            ) from e

    @api.constrains('domain')
    def _check_domain(self):
        for rec in self:
            if rec.domain:
                rec._get_domain()

    def action_view_members(self):
        """Open res.partner list view filtered by this segment's domain."""
        self.ensure_one()
        domain = self._get_domain()
        return {
            'type': 'ir.actions.act_window',
            'name': self.name,
            'res_model': 'res.partner',
            'view_mode': 'tree,form',
            'domain': domain,
            'context': {
                'default_is_company': False,
                'res_partner_search_mode': 'customer',
            },
        }
