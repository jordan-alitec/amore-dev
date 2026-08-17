'''
Created on Oct 13, 2022

@author: Zuhair Hammadi
'''
from odoo import models
from odoo.http import request

class IrQWeb(models.AbstractModel):
    _inherit = 'ir.qweb'
        
    def _prepare_environment(self, values):
        if request and request.session.impersonate_uid:  # @UndefinedVariable
            values['impersonate'] = True
        return super(IrQWeb, self)._prepare_environment(values)