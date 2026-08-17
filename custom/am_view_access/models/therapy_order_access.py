# -*- coding: utf-8 -*-

from odoo import _, models
from odoo.exceptions import UserError


THERAPY_LIMITED_EDIT_CAPABILITY = 'am_view_access.cap_wellness_therapy_limited_edit'
THERAPY_DEDUCT_CAPABILITY = 'am_view_access.cap_wellness_therapy_deduct'


class TherapyOrder(models.Model):
    _inherit = 'therapy.order'

    def _check_therapy_limited_edit_access(self):
        user = self.env.user
        if not user.has_group(THERAPY_LIMITED_EDIT_CAPABILITY) and not user.has_group('base.group_system'):
            raise UserError(_("You do not have permission to update therapy order details."))

    def _check_therapy_deduct_access(self):
        user = self.env.user
        if not user.has_group(THERAPY_DEDUCT_CAPABILITY) and not user.has_group('base.group_system'):
            raise UserError(_("You do not have permission to deduct therapy packages."))

    def write(self, vals):
        limited_fields = {'note', 'line_ids'}
        deduct_fields = {'deduction_line_ids', 'state', 'deductor_id', 'deduction_date'}
        if deduct_fields.intersection(vals):
            self._check_therapy_deduct_access()
        elif limited_fields.intersection(vals):
            self._check_therapy_limited_edit_access()
        return super().write(vals)

    def action_confirm(self):
        self._check_therapy_deduct_access()
        return super().action_confirm()


class TherapyOrderLine(models.Model):
    _inherit = 'therapy.order.line'

    def _check_therapy_limited_edit_access(self):
        self.order_id._check_therapy_limited_edit_access()

    def _check_therapy_deduct_access(self):
        self.order_id._check_therapy_deduct_access()

    def write(self, vals):
        if {'deduction_line_id'}.intersection(vals):
            self._check_therapy_deduct_access()
        elif {'product_activity_id', 'therapist_id', 'qty', 'note'}.intersection(vals):
            self._check_therapy_limited_edit_access()
        return super().write(vals)

    def button_remove_deduction(self):
        self._check_therapy_deduct_access()
        return super().button_remove_deduction()

    def button_deduction_line(self):
        self._check_therapy_deduct_access()
        return super().button_deduction_line()

    def button_delete(self):
        self._check_therapy_limited_edit_access()
        return super().button_delete()


class WizServiceTherapyPackageSelectLine(models.TransientModel):
    _inherit = 'wiz.service.therapy.package.select.line'

    def action_select(self):
        self.wiz_id.therapy_order_id._check_therapy_deduct_access()
        return super().action_select()


class WizSelectPackageDeduction(models.TransientModel):
    _inherit = 'wiz.select.package.deduction'

    def action_select(self):
        self.therapy_order_id._check_therapy_deduct_access()
        return super().action_select()
