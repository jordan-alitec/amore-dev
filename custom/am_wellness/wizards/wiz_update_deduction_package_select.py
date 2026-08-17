from datetime import timedelta

from odoo import fields, models
import logging

_logger = logging.getLogger(__name__)

LOCAL_TZ = 8


class WizUpdateDeductionPackageSelect(models.TransientModel):
    _name = 'wiz.update.deduction.package.select'
    _description = 'Select Replacement Package for Deduction Update'

    therapy_line_id = fields.Many2one('therapy.order.line', 'Therapy Line', required=True)
    wiz_update_line_id = fields.Many2one('wiz.update.deduction.line', 'Update Deduction Line')
    line_ids = fields.One2many('wiz.update.deduction.package.select.line', 'wiz_id', 'Available Packages')


class WizUpdateDeductionPackageSelectLine(models.TransientModel):
    _name = 'wiz.update.deduction.package.select.line'
    _description = 'Replacement Package Selection Line'

    wiz_id = fields.Many2one('wiz.update.deduction.package.select', 'Wizard', ondelete='cascade')
    type = fields.Selection([('service', 'Service'), ('credit', 'Credit')], 'Type')
    combo_package_id = fields.Many2one('combo.package', 'Combo Package')
    member_id = fields.Many2one('res.partner', string='Owner')
    purchase_date = fields.Date('Purchase Date')
    product_name = fields.Char('Product Name')
    product_code = fields.Char('Product Code')
    credit_package_id = fields.Many2one('credit.package', 'Credit Package')
    service_package_id = fields.Many2one('service.package', 'Service Package')
    remaining = fields.Float('Remaining')
    package_ref = fields.Char('Package Ref')

    def action_select(self):
        self.ensure_one()
        therapy_line = self.wiz_id.therapy_line_id
        therapy_order = therapy_line.order_id

        old_package_ref = therapy_line.package_ref
        old_deduction_line = therapy_line.deduction_line_id

        # 1. Cancel the existing package usage
        if old_deduction_line and old_deduction_line.usage_id:
            old_deduction_line.usage_id.button_cancel()

        # 2. Remove old deduction line (sets therapy_line.deduction_line_id to False)
        therapy_line.button_remove_deduction()

        # 3. Create new deduction line
        deduction_vals = self._prepare_deduction_vals()
        new_deduction = self.env['therapy.deduction.line'].create(deduction_vals)

        # 4. Link therapy line → new deduction line, and update remaining estimate
        therapy_line.deduction_line_id = new_deduction
        new_deduction.remaining_estimate = self.remaining - new_deduction.amount

        # 5. Create and confirm the new package usage
        usage_vals = new_deduction._prepare_vals_package_usage()
        deduction_datetime = therapy_order.deduction_date or fields.Datetime.now()
        deduction_datetime = deduction_datetime + timedelta(hours=LOCAL_TZ)
        usage_vals['deduction_date'] = deduction_datetime.date()

        usage_id = self.env['package.usage'].create(usage_vals)
        new_deduction.usage_id = usage_id
        usage_id.button_confirm()
        new_deduction.amount = -usage_id.amount

        # 6. Post log on the therapy order
        therapy_order.message_post(
            body=(
                f"Deduction updated by {self.env.user.name}: "
                f"<b>{therapy_line.product_activity_id.display_name}</b> — "
                f"package changed from <i>{old_package_ref}</i> to <i>{new_deduction.package_ref}</i>"
            )
        )

        return {'type': 'ir.actions.act_window_close'}

    def _prepare_deduction_vals(self):
        therapy_line = self.wiz_id.therapy_line_id
        therapy_order = therapy_line.order_id
        activity_id = therapy_line.product_activity_id

        if self.type == 'service':
            package_id = self.service_package_id
            if self.service_package_id.parent_package_id:
                package_ref = str(self.service_package_id.parent_package_id.id)
            elif self.service_package_id.combo_package_id:
                package_ref = str(self.service_package_id.combo_package_id.id)
            else:
                package_ref = str(self.service_package_id.id)
        else:
            package_id = self.credit_package_id
            package_ref = str(self.credit_package_id.id)

        existing = therapy_order.deduction_line_ids
        sequence = (max(existing.mapped('sequence')) + 10) if existing else 10

        return {
            'order_id': therapy_order.id,
            'type': self.type,
            'combo_package_id': self.combo_package_id.id,
            'sequence': sequence,
            'package_number': package_id.name,
            'package_ref': package_ref,
            'service_package_id': self.type == 'service' and package_id.id or False,
            'credit_package_id': self.type == 'credit' and package_id.id or False,
            'product_id': package_id.product_id.id,
            'purchase_date': self.purchase_date,
            'expiry_date': package_id.expiry_date,
            'remaining': self.remaining,
            'free_credit': self.credit_package_id and self.credit_package_id.free_credit or 0,
            'therapist_id': therapy_line.therapist_id.id,
            'product_activity_id': activity_id.id,
            'activity_description': activity_id.code,
            'note': therapy_line.note,
            'qty': therapy_line.qty,
        }
