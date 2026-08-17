# -*- coding: utf-8 -*-
import odoo
from odoo import http, _
from odoo.addons.web.controllers.home import SIGN_UP_REQUEST_PARAMS
from odoo.addons.web.controllers.utils import ensure_db
from odoo.addons.website.controllers import main as website_main
from odoo.http import request

from ..models.ir_http import AM_LOGIN_BRANCH_SESSION_KEY


class Website(website_main.Website):
    """Extend website login: pick res.company on the form, then align session, cids cookie, and frontend env."""

    def _am_login_parse_company_id(self, raw):
        if isinstance(raw, (list, tuple)):
            raw = raw[0] if raw else None
        try:
            return int(raw)
        except (TypeError, ValueError):
            return None

    def _am_login_apply_branch(self, uid, company_id_raw):
        request.update_env(user=uid)
        user = request.env.user
        cid = self._am_login_parse_company_id(company_id_raw)
        allowed = user.company_ids.ids
        if cid not in allowed:
            cid = user.company_id.id
        ordered = [cid] + [c for c in allowed if c != cid]
        request.session[AM_LOGIN_BRANCH_SESSION_KEY] = cid
        ctx = dict(request.session.context)
        ctx['allowed_company_ids'] = ordered
        request.session.context = ctx

    def _am_login_set_cids_cookie(self, response):
        ordered = request.session.context.get('allowed_company_ids')
        if not ordered:
            ordered = request.env.user.company_id.ids
        response.set_cookie(
            'cids',
            ','.join(str(c) for c in ordered),
            max_age=http.SESSION_LIFETIME,
            httponly=False,
            samesite='Lax',
            path='/',
        )

    @http.route(website=True, auth='public', sitemap=False)
    def web_login(self, redirect=None, **kw):
        ensure_db()
        request.params['login_success'] = False
        if request.httprequest.method == 'GET' and redirect and request.session.uid:
            return request.redirect(redirect)

        if request.env.uid is None:
            if request.session.uid is None:
                request.env['ir.http']._auth_method_public()
            else:
                request.update_env(user=request.session.uid)

        values = {k: v for k, v in request.params.items() if k in SIGN_UP_REQUEST_PARAMS}
        try:
            values['databases'] = http.db_list()
        except odoo.exceptions.AccessDenied:
            values['databases'] = None

        companies = request.env['res.company'].sudo().search([('active', '=', True)], order='name')
        values['login_branch_companies'] = companies
        values['show_branch_selector'] = len(companies) > 1
        raw_cid = request.params.get('company_id')
        if isinstance(raw_cid, (list, tuple)):
            raw_cid = raw_cid[0] if raw_cid else None
        values['company_id'] = raw_cid
        try:
            values['selected_company_id'] = int(raw_cid) if raw_cid else 0
        except ValueError:
            values['selected_company_id'] = 0

        if request.httprequest.method == 'POST':
            try:
                uid = request.session.authenticate(
                    request.db, request.params['login'], request.params['password']
                )
                request.params['login_success'] = True
                self._am_login_apply_branch(uid, raw_cid)
                response = request.redirect(self._login_redirect(uid, redirect=redirect))
                self._am_login_set_cids_cookie(response)
                return response
            except odoo.exceptions.AccessDenied as e:
                if e.args == odoo.exceptions.AccessDenied().args:
                    values['error'] = _('Wrong login/password')
                else:
                    values['error'] = e.args[0]
        else:
            if 'error' in request.params and request.params.get('error') == 'access':
                values['error'] = _(
                    'Only employees can access this database. Please contact the administrator.'
                )

        if 'login' not in values and request.session.get('auth_login'):
            values['login'] = request.session.get('auth_login')

        if not odoo.tools.config['list_db']:
            values['disable_database_manager'] = True

        response = request.render('web.login', values)
        response.headers['Cache-Control'] = 'no-cache'
        response.headers['X-Frame-Options'] = 'SAMEORIGIN'
        response.headers['Content-Security-Policy'] = "frame-ancestors 'self'"
        return response
