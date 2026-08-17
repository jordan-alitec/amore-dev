from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizServiceTherapyPackageSelectLine(models.TransientModel):
    _inherit = 'wiz.service.therapy.package.select.line'

    show_anniversary_promo = fields.Boolean('Anniversary Promo')

    def button_anniversary_promo(self):
        vals = self._prepare_deduction_vals()
        vals['use_birthday_discount'] = True
        deduction_id = self.env['therapy.deduction.line'].create(vals)
        self.wiz_id.service_line_id.deduction_line_id = deduction_id
        amount = deduction_id.amount
        deduction_id.write({'remaining_estimate': self.remaining - amount})
        return


class WizUpdateDeductionPackageSelectLine(models.TransientModel):
    _inherit = 'wiz.update.deduction.package.select.line'

    show_anniversary_promo = fields.Boolean('Anniversary Promo')

    def button_anniversary_promo(self):
        from datetime import timedelta
        LOCAL_TZ = 8

        self.ensure_one()
        therapy_line = self.wiz_id.therapy_line_id
        therapy_order = therapy_line.order_id

        old_package_ref = therapy_line.package_ref
        old_deduction_line = therapy_line.deduction_line_id

        if old_deduction_line and old_deduction_line.usage_id:
            old_deduction_line.usage_id.button_cancel()

        therapy_line.button_remove_deduction()

        deduction_vals = self._prepare_deduction_vals()
        deduction_vals['use_birthday_discount'] = True
        new_deduction = self.env['therapy.deduction.line'].create(deduction_vals)

        therapy_line.deduction_line_id = new_deduction
        new_deduction.remaining_estimate = self.remaining - new_deduction.amount

        usage_vals = new_deduction._prepare_vals_package_usage()
        deduction_datetime = therapy_order.deduction_date or fields.Datetime.now()
        deduction_datetime = deduction_datetime + timedelta(hours=LOCAL_TZ)
        usage_vals['deduction_date'] = deduction_datetime.date()

        usage_id = self.env['package.usage'].create(usage_vals)
        new_deduction.usage_id = usage_id
        usage_id.button_confirm()
        new_deduction.amount = -usage_id.amount

        therapy_order.message_post(
            body=(
                f"Deduction updated (Anniversary) by {self.env.user.name}: "
                f"<b>{therapy_line.product_activity_id.display_name}</b> — "
                f"package changed from <i>{old_package_ref}</i> to <i>{new_deduction.package_ref}</i>"
            )
        )

        return {'type': 'ir.actions.act_window_close'}

