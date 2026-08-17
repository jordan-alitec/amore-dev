# -*- coding: utf-8 -*-
from odoo import models
from odoo.http import request

# Session key set on successful login (controller).
AM_LOGIN_BRANCH_SESSION_KEY = 'am_login_branch_company_id'


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def session_info(self):
        """Standard web.session_info() resets session.context from context_get(), which drops
        allowed_company_ids set at login. Re-apply branch from session so backend matches selection.
        """
        res = super().session_info()
        if not request.session.uid:
            return res
        raw = request.session.get(AM_LOGIN_BRANCH_SESSION_KEY)
        if raw is None:
            return res
        user = self.env.user
        try:
            cid = int(raw)
        except (TypeError, ValueError):
            return res
        allowed = user.company_ids.ids
        if cid not in allowed:
            return res
        ordered = [cid] + [c for c in allowed if c != cid]
        ctx = dict(request.session.context)
        ctx['allowed_company_ids'] = ordered
        request.session.context = ctx
        request.update_context(allowed_company_ids=ordered)

        uc = dict(res.get('user_context') or {})
        uc['allowed_company_ids'] = ordered
        res['user_context'] = uc
        res['company_id'] = cid
        if 'user_companies' in res:
            res['user_companies'] = dict(res['user_companies'])
            res['user_companies']['current_company'] = cid
        return res

    @classmethod
    def _frontend_pre_dispatch(cls):
        super()._frontend_pre_dispatch()
        cid = request.session.get(AM_LOGIN_BRANCH_SESSION_KEY)
        if cid is None:
            return
        user = request.env.user
        website = request.env['website'].get_current_website()
        if user.id == website.sudo()._get_cached('user_id'):
            return
        try:
            cid = int(cid)
        except (TypeError, ValueError):
            return
        company_ids = user.sudo()._get_company_ids()
        if cid not in company_ids:
            return
        ordered = [cid] + [c for c in company_ids if c != cid]
        request.update_context(allowed_company_ids=ordered)
