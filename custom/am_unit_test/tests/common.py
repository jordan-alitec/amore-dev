# -*- coding: utf-8 -*-

from odoo.tests.common import TransactionCase


class AmUnitTestCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company

    @classmethod
    def create_test_user(cls, name_prefix="am_unit_test"):
        login = "%s_%s@example.com" % (name_prefix, cls.env.cr.dbname)
        return cls.env["res.users"].create(
            {
                "name": "%s User" % name_prefix,
                "login": login,
                "email": login,
                "company_id": cls.company.id,
                "company_ids": [(6, 0, [cls.company.id])],
                "groups_id": [(4, cls.env.ref("base.group_user").id)],
            }
        )
