from datetime import date, datetime

from odoo import api, fields, models, _
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    @api.model
    def _priced_package_domain_for_partner(self, partner):
        return [
            ('partner_id', '=', partner.id),
            ('tendered_amount', '>', 0),
        ]

    def button_create_package(self):
        self.ensure_one()
        # When called from API with partner in context, run trial claim and return action to new package
        partner_id = self.env.context.get('claim_trial_partner_id')
        if partner_id:
            partner = self.env['res.partner'].browse(partner_id)
            if partner.exists():
                package = self.claim_trial_package_for_partner(partner, product_variant=None)
                if package:
                    return {
                        'type': 'ir.actions.act_window',
                        'name': _('New Package'),
                        'view_mode': 'form',
                        'res_model': package._name,
                        'views': [(False, 'form')],
                        'target': 'current',
                        'res_id': package.id,
                    }
        vals = {
            'product_id': self.id
        }
        wiz_id = self.env['wiz.package.from.product'].create(vals)
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Create a Member Package',
            'view_mode': 'form',
            'res_model': 'wiz.package.from.product',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id
        }
        return action

    def claim_trial_package_for_partner(self, partner, product_variant=None):
        """
        Validate trial rules and create a package for the partner.
        - $0 trial: can claim any time; each trial product can be claimed once only.
        - >$0 trial: can only claim when partner has no existing packages; once only.
        :param partner: res.partner record
        :param product_variant: optional product.product (variant); if not set, uses product_variant_id
        :return: created service.package or credit.package record
        """
        self.ensure_one()
        if self.am_type not in ['service', 'credit']:
            raise ValidationError(
                _("Package type '%s' is not eligible for trial claim. Only 'service' and 'credit' packages are allowed.", self.am_type)
            )
        if not partner:
            raise ValidationError(_('Missing information: customer'))

        product = product_variant or self.product_variant_id
        if not product:
            raise ValidationError(_('Product has no variant.'))

        price = (product.list_price or self.list_price or 0)
        is_free_trial = (price == 0)

        # Once-only: partner must not have already claimed this trial product
        existing_service = self.env['service.package'].sudo().search_count([
            ('partner_id', '=', partner.id),
            ('product_id', '=', product.id),
        ])
        existing_credit = self.env['credit.package'].sudo().search_count([
            ('partner_id', '=', partner.id),
            ('product_id', '=', product.id),
        ])
        if existing_service or existing_credit:
            raise ValidationError(_('You have already claimed this trial package. Each trial can only be claimed once.'))

        # Trial > $0: can only claim if partner has no packages at all
        if not is_free_trial:
            has_any_service = self.env['service.package'].sudo().search_count(
                self._priced_package_domain_for_partner(partner)
            )
            has_any_credit = self.env['credit.package'].sudo().search_count(
                self._priced_package_domain_for_partner(partner)
            )
            if has_any_service or has_any_credit:
                raise ValidationError(
                    _('Free trial packages can only be claimed when you have no packages.')
                )

        # Date validity: today must be between start_date and end_date
        today = fields.Date.today()

        def _as_date(value):
            if not value:
                return None
            if isinstance(value, datetime):
                return value.date()
            if isinstance(value, date):
                return value
            if isinstance(value, str):
                try:
                    return fields.Date.from_string(value)
                except Exception:
                    return None
            return None

        start_date = _as_date(product.start_date if hasattr(product, 'start_date') else None) or _as_date(getattr(self, 'start_date', None))
        end_date = _as_date(product.end_date if hasattr(product, 'end_date') else None) or _as_date(getattr(self, 'end_date', None))

        if start_date and today < start_date:
            raise ValidationError(
                _('Package is not yet available. Start date: %s', start_date.strftime('%Y-%m-%d'))
            )
        if end_date and today > end_date:
            raise ValidationError(
                _('Package has expired. End date: %s', end_date.strftime('%Y-%m-%d'))
            )

        return self._create_package_record(partner, product_variant=product, purchase_date=today)

    def _create_package_record(self, partner_id, product_variant=None, **kwargs):
        """Create package for partner and return the record (no action)."""
        self.ensure_one()
        if self.am_type not in ['service', 'credit']:
            raise UserError(_('Unable to create a package from this product. Please check the package type'))
        if not partner_id:
            raise UserError(_('Missing information: customer'))

        product = product_variant or self.product_variant_id
        if not product:
            raise UserError(_('Product has no variant.'))

        vals = {
            'partner_id': partner_id.id if hasattr(partner_id, 'id') else partner_id,
            'product_id': product.id,
            'purchase_date': kwargs.get('purchase_date', fields.Date.today()),
            'origin': kwargs.get('origin', False),
            'note': kwargs.get('note', False),
        }
        package_amount = product.list_price or self.list_price or 0
        if self.am_type == 'credit':
            model_name = 'credit.package'
            vals['original_amount'] = package_amount
            vals['package_discount'] = getattr(self, 'package_discount', 0)
            vals['amount'] = package_amount
            vals['tendered_amount'] = package_amount
            vals['unamortized_amount'] = package_amount
        elif self.am_type == 'service':
            model_name = 'service.package'
            qty = getattr(product, 'package_qty', None) or getattr(self, 'package_qty', 0)
            vals['purchased_qty'] = qty
            vals['qty'] = qty
            vals['original_amount'] = package_amount
            vals['amount'] = package_amount
            vals['tendered_amount'] = package_amount
            vals['unamortized_amount'] = package_amount
        else:
            return None

        return self.env[model_name].create(vals)

    def _create_package(self, partner_id, **kwargs):
        self.ensure_one()
        record = self._create_package_record(partner_id, product_variant=None, **kwargs)
        if not record:
            return None
        action = {
            'type': 'ir.actions.act_window',
            'name': _('New Package'),
            'view_mode': 'form',
            'res_model': record._name,
            'views': [(False, 'form')],
            'target': 'current',
            'res_id': record.id,
        }
        return action
