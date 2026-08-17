# -*- coding: utf-8 -*-
import logging

from odoo import api, models, SUPERUSER_ID
from odoo.exceptions import AccessDenied
from odoo.http import request

_logger = logging.getLogger(__name__)


class ResUsers(models.Model):
    _inherit = 'res.users'

    @classmethod
    def _login(cls, db, login, password, user_agent_env):
        ip = request.httprequest.environ.get('REMOTE_ADDR') if request else None
        if ip:
            try:
                with cls.pool.cursor() as cr:
                    env = api.Environment(cr, SUPERUSER_ID, {})
                    mapping = env['auth.ip.mapping'].search(
                        [('ip_address', '=', ip), ('active', '=', True)],
                        limit=1,
                    )
                    if mapping:
                        user = mapping.user_id
                        if not user.active:
                            raise AccessDenied()
                        user._update_last_login()
                        _logger.info(
                            "IP auto-login: db=%s user=%s ip=%s",
                            db, user.login, ip,
                        )
                        return user.id
            except AccessDenied:
                raise
            except Exception:
                _logger.exception("IP mapping lookup failed for ip=%s", ip)

        return super()._login(db, login, password, user_agent_env)
