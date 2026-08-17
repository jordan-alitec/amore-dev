# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.http import request
from odoo.osv import expression


def _am_parse_cids_from_request():
    """Return company ids from the web client `cids` cookie (comma or dash separated)."""
    if not request or not getattr(request, 'httprequest', None):
        return []
    raw = request.httprequest.cookies.get('cids') or ''
    out = []
    for token in raw.replace('-', ',').split(','):
        token = token.strip()
        if token.isdigit():
            out.append(int(token))
    return out


class AmPosTerminal(models.Model):
    _name = 'am.pos.terminal'
    _description = 'POS Terminal'
    _order = 'sequence, name'

    name = fields.Char(required=True, translate=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        index=True,
        help='Leave empty for a terminal available in every company. '
             'If set, the terminal applies only to that company.',
    )
    show_in_odoo = fields.Boolean(
        string='Show in Odoo',
        default=True,
        help='If enabled, this terminal appears in the backend switcher for users who can access it. '
             'Disable to keep the terminal out of the UI while still using it elsewhere.',
    )
    color = fields.Char(
        string='Header color',
        help='CSS color for the backend navbar accent (e.g. #2E7D32 or rgb(46,125,50)).',
        default='#E1E000',
    )
    sequence = fields.Integer(default=10)

    @api.model
    def _am_active_company_ids(self):
        """Companies currently active in the client (cids cookie) ∩ user's allowed companies.

        Falls back to ``allowed_company_ids`` in context, then ``env.companies``, then
        ``env.company`` so RPC and tests behave without a browser request.
        """
        env = self.env
        user = env.user
        allowed_user = set(user.company_ids.ids)

        ids = []
        for cid in _am_parse_cids_from_request():
            if cid in allowed_user:
                ids.append(cid)

        if not ids:
            ctx = env.context.get('allowed_company_ids')
            if ctx:
                ids = [c for c in ctx if c in allowed_user]

        if not ids:
            ids = [c for c in env.companies.ids if c in allowed_user]

        if not ids:
            c = env.company.id
            if c in allowed_user:
                ids = [c]

        seen = set()
        uniq = []
        for i in ids:
            if i not in seen:
                seen.add(i)
                uniq.append(i)
        return uniq

    @api.model
    def _am_terminal_domain_current_env(self):
        """Domain for terminals shown in the backend switcher for the current active company set."""
        cids = self._am_active_company_ids()
        domain = [
            ('active', '=', True),
            ('show_in_odoo', '=', True),
        ]
        if cids:
            domain = expression.AND([
                domain,
                ['|', ('company_id', '=', False), ('company_id', 'in', cids)],
            ])
        else:
            domain = expression.AND([
                domain,
                [('company_id', '=', False)],
            ])
        return domain

    @api.model
    def _am_require_context_terminal_id(self):
        """Require ``pos_terminal_id`` in context for sale flows; return id, or False if skipped."""
        if self.env.context.get('skip_am_pos_terminal_check'):
            return False
        tid = self.env.context.get('pos_terminal_id')
        if not tid and self.env.context.get('from_am_mobile_api'):
            tid = int(
                self.env['ir.config_parameter']
                .sudo()
                .get_param('am_mobile_api.mobile_api_terminal_id', default='0')
                or 0
            ) or False
        if not tid or not self.browse(tid).exists():
            raise UserError(
                _(
                    'Please sign in to one POS terminal before proceeding with a sale transaction.'
                )
            )
        user = self.env.user
        if user.allowed_pos_terminal_ids and tid not in user.allowed_pos_terminal_ids.ids:
            raise UserError(
                _(
                    'You are not allowed to sign in to this POS terminal. Please choose an allowed terminal.'
                )
            )
        return tid
