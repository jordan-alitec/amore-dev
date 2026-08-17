import logging

from odoo import models

_logger = logging.getLogger(__name__)


class PackageExtension(models.Model):
    _inherit = 'package.extension'

    def _enqueue_package_extension_notification(self, template_code):
        for extension in self:
            if not extension.partner_id or not extension.partner_id.membership:
                continue
            extra = {
                'package_type': extension.package_type or '',
                'start_date': extension.missed_period_date_start or '',
                'end_date': extension.missed_period_date_end or '',
                'data': {
                    'deep_link': '/packages/extensions',
                    'package_extension_id': extension.id,
                },
            }
            try:
                self.env['am.mobile.notification.queue'].sudo().enqueue_from_template(
                    template_code=template_code,
                    record=extension,
                    target_member_ref=extension.partner_id.membership,
                    extra_context=extra,
                )
            except Exception:
                _logger.exception(
                    "Failed to enqueue package extension notification %s for %s",
                    template_code,
                    extension.id,
                )

    def button_approve(self):
        res = super().button_approve()
        self._enqueue_package_extension_notification('package_extension_approved')
        return res

    def button_reject(self):
        res = super().button_reject()
        # If the base flow opens a wizard, the record is not rejected yet.
        if isinstance(res, dict) and res.get("type") == "ir.actions.act_window":
            return res

        if any(extension.state != "rejected" for extension in self):
            return res

        self._enqueue_package_extension_notification("package_extension_rejected")
        return res
