from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import xmlrpc.client

import logging

_logger = logging.getLogger(__name__)


class ResCompany(models.Model):
    _inherit = 'res.company'

    @api.model
    def _get_connection_param(self):
        vals = {
            'login': 'admin',
            'password': '123',
            'host': 'localhost:8069',
            'db_name': 'amore_account',
        }
        return vals

    @api.model
    def remote_login(self, username, password):
        param = self._get_connection_param()
        host = f'http://{param["host"]}'
        db = param['db_name']

        common = xmlrpc.client.ServerProxy(f'{host}/xmlrpc/2/common')
        uid = common.authenticate(db, username, password, {})
        return uid

    @api.model
    def remote_call(self, model, method, *args):
        param = self._get_connection_param()
        host = f'http://{param["host"]}'
        db = param['db_name']
        username = param['login']
        password = param['password']

        uid = self.remote_login(username, password)
        models = xmlrpc.client.ServerProxy(f'{host}/xmlrpc/2/object')
        return models.execute_kw(db, uid, password, model, method, args)
