# -*- coding: utf-8 -*-
from odoo import fields, models


class ServicePackage(models.Model):
    _inherit = 'service.package'

    is_referral_gift = fields.Boolean(string='Referral Gift', default=False)


class CreditPackage(models.Model):
    _inherit = 'credit.package'

    is_referral_gift = fields.Boolean(string='Referral Gift', default=False)


class CombinedPackageView(models.Model):
    _inherit = 'combined.package.view'

    is_referral_gift = fields.Boolean(string='Referral Gift')

    def _credit_package_columns(self):
        return super()._credit_package_columns() + ", cp.is_referral_gift"

    def _service_package_columns(self):
        return super()._service_package_columns() + ", sp.is_referral_gift"
