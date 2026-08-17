# -*- coding: utf-8 -*-

import logging
from datetime import date, datetime

import requests

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

CATALOG_SYNC_PATH = '/api/odoo/catalog-update'
CATALOG_SYNC_AUTH = 'Basic 123456'
CATALOG_SYNC_TIMEOUT = 15
SKIP_SYNC_CTX_KEY = 'amore_mobile_apps_skip_catalog_sync'
PACKAGE_TYPES = {'service', 'credit', 'combined'}


def _catalog_sync_as_date(value):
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


def _catalog_sync_date_string(value):
    value = _catalog_sync_as_date(value)
    return value.strftime('%Y-%m-%d') if value else None


def _catalog_sync_package_state(product):
    today = fields.Date.context_today(product)
    start_date = _catalog_sync_as_date(getattr(product, 'start_date', False))
    end_date = _catalog_sync_as_date(getattr(product, 'end_date', False))
    if start_date and end_date:
        if today < start_date:
            return 'upcoming'
        if start_date <= today <= end_date:
            return 'valid'
        return 'expired'
    if end_date:
        return 'valid' if today <= end_date else 'expired'
    return 'valid'


def _catalog_sync_days_until_expiry(product):
    today = fields.Date.context_today(product)
    end_date = _catalog_sync_as_date(getattr(product, 'end_date', False))
    if end_date and today <= end_date:
        return (end_date - today).days
    if end_date:
        return 0
    return None


def _catalog_sync_is_package(product):
    tmpl = product.product_tmpl_id
    if tmpl.detailed_type != 'service':
        return False
    if tmpl.am_type in PACKAGE_TYPES:
        return True
    return any(
        [
            bool(getattr(tmpl, 'package_qty', 0) or 0),
            bool(getattr(tmpl, 'package_discount', 0.0) or 0.0),
            bool(getattr(tmpl, 'free_session', 0) or 0),
            bool(getattr(tmpl, 'free_credit', 0.0) or 0.0),
            bool(getattr(tmpl, 'unlimited', False)),
            bool(getattr(tmpl, 'upgradable', False)),
            bool(getattr(tmpl, 'no_conversion_allowed', False)),
            bool(getattr(tmpl, 'sub_service_package_id', False)),
            bool(getattr(tmpl, 'package_ids', False)),
        ]
    )


def _catalog_sync_route(product):
    tmpl = product.product_tmpl_id
    if getattr(tmpl, 'is_event', False):
        return 'event_products'
    if _catalog_sync_is_package(product):
        return 'packages'
    return 'products'


def _catalog_sync_payload_item(product, event, delete=False):
    route = _catalog_sync_route(product)
    tmpl = product.product_tmpl_id

    if delete:
        id_key = {
            'products': 'product_id',
            'packages': 'package_id',
            'event_products': 'event_product_id',
        }[route]
        return route, {
            'event': event,
            id_key: product.id,
        }

    base_product = {
        'id': product.id,
        'name': product.name or '',
        'product_code': product.default_code or '',
    }

    if route == 'products':
        base_product.update(
            {
                'product_description': product.description_sale or product.name or '',
                'division': getattr(tmpl, 'division', '') or '',
                'detailed_type': product.detailed_type or '',
                'price': float(product.list_price or 0.0),
                'list_price': float(product.list_price or 0.0),
            }
        )
        return route, {
            'event': event,
            'product': base_product,
        }

    if route == 'packages':
        amount = float(product.list_price or 0.0)
        original_amount = amount
        package_discount = float(getattr(tmpl, 'package_discount', 0.0) or 0.0)
        if 0 < package_discount < 100:
            original_amount = amount / (1.0 - package_discount / 100.0)
        state = _catalog_sync_package_state(product)

        base_product.update(
            {
                'product_description': product.description_sale or product.name or '',
                'division': getattr(tmpl, 'division', '') or '',
                'package_type': tmpl.am_type or '',
                'original_amount': original_amount,
                'amount': amount,
                'sale_date': _catalog_sync_date_string(getattr(tmpl, 'start_date', False)),
                'expiry_date': _catalog_sync_date_string(getattr(tmpl, 'end_date', False)),
                'start_date': _catalog_sync_date_string(getattr(tmpl, 'start_date', False)),
                'end_date': _catalog_sync_date_string(getattr(tmpl, 'end_date', False)),
                'validity': int(getattr(tmpl, 'duration', 0) or 0),
                'validity_uom': getattr(tmpl, 'duration_unit', '') or '',
                'state': state,
                'days_until_expiry': _catalog_sync_days_until_expiry(product),
                'usage_percentage': 0,
                'is_purchasable': bool(getattr(product, 'sale_ok', False) and state == 'valid'),
                'price': amount,
                'total_amount': amount,
            }
        )
        return route, {
            'event': event,
            'package': base_product,
        }

    # event_products
    base_product.update(
        {
            'product_tmpl_id': tmpl.id,
            'list_price': float(product.list_price or 0.0),
            'sale_date': _catalog_sync_date_string(getattr(tmpl, 'start_date', False)),
            'expiry_date': _catalog_sync_date_string(getattr(tmpl, 'end_date', False)),
            'state': _catalog_sync_package_state(product),
        }
    )
    return route, {
        'event': event,
        'event_product': base_product,
    }


def _catalog_sync_payload(records, event, delete=False):
    payload = {
        'products': [],
        'packages': [],
        'event_products': [],
    }
    for product in records.sudo():
        route, item = _catalog_sync_payload_item(product, event, delete=delete)
        if route and item:
            payload[route].append(item)
    return {key: value for key, value in payload.items() if value}


def _catalog_sync_send(env, payload):
    if not payload:
        return

    icp = env['ir.config_parameter'].sudo()
    base_url = (icp.get_param('amore.mobile_apps_base_url') or '').strip()
    if not base_url:
        _logger.info(
            'Catalog sync skipped because amore.mobile_apps_base_url is not configured.'
        )
        return

    url = icp.amore_mobile_apps_url(CATALOG_SYNC_PATH)
    if not url:
        _logger.info('Catalog sync skipped because the catalog endpoint URL could not be resolved.')
        return

    headers = {
        'Authorization': CATALOG_SYNC_AUTH,
        'Content-Type': 'application/json',
    }

    try:
        response = requests.post(
            url,
            json=payload,
            headers=headers,
            timeout=CATALOG_SYNC_TIMEOUT,
        )
        if not response.ok:
            _logger.warning(
                'Catalog sync API failed (status=%s): %s',
                response.status_code,
                (response.text or '')[:500],
            )
    except Exception as exc:
        _logger.exception('Catalog sync API error: %s', exc)


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def _amore_mobile_apps_catalog_products(self):
        return self.mapped('product_variant_ids')

    def _amore_mobile_apps_catalog_sync(self, event, delete=False):
        products = self._amore_mobile_apps_catalog_products()
        payload = _catalog_sync_payload(products, event, delete=delete)
        _catalog_sync_send(self.env, payload)

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get(SKIP_SYNC_CTX_KEY):
            return super(ProductTemplate, self).create(vals_list)
        records = super(ProductTemplate, self.with_context(
            **{SKIP_SYNC_CTX_KEY: True}
        )).create(vals_list)
        records._amore_mobile_apps_catalog_sync('created')
        return records

    def write(self, vals):
        if self.env.context.get(SKIP_SYNC_CTX_KEY):
            return super(ProductTemplate, self).write(vals)
        result = super(ProductTemplate, self.with_context(
            **{SKIP_SYNC_CTX_KEY: True}
        )).write(vals)
        self._amore_mobile_apps_catalog_sync('updated')
        return result

    def unlink(self):
        if self.env.context.get(SKIP_SYNC_CTX_KEY):
            return super(ProductTemplate, self).unlink()
        products = self._amore_mobile_apps_catalog_products()
        payload = _catalog_sync_payload(products, 'deleted', delete=True)
        result = super(ProductTemplate, self.with_context(
            **{SKIP_SYNC_CTX_KEY: True}
        )).unlink()
        _catalog_sync_send(self.env, payload)
        return result


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _amore_mobile_apps_catalog_sync(self, event, delete=False):
        payload = _catalog_sync_payload(self, event, delete=delete)
        _catalog_sync_send(self.env, payload)

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get(SKIP_SYNC_CTX_KEY):
            return super(ProductProduct, self).create(vals_list)
        records = super(ProductProduct, self.with_context(
            **{SKIP_SYNC_CTX_KEY: True}
        )).create(vals_list)
        records._amore_mobile_apps_catalog_sync('created')
        return records

    def write(self, vals):
        if self.env.context.get(SKIP_SYNC_CTX_KEY):
            return super(ProductProduct, self).write(vals)
        result = super(ProductProduct, self.with_context(
            **{SKIP_SYNC_CTX_KEY: True}
        )).write(vals)
        self._amore_mobile_apps_catalog_sync('updated')
        return result

    def unlink(self):
        if self.env.context.get(SKIP_SYNC_CTX_KEY):
            return super(ProductProduct, self).unlink()
        products = self.sudo()
        payload = _catalog_sync_payload(products, 'deleted', delete=True)
        result = super(ProductProduct, self.with_context(
            **{SKIP_SYNC_CTX_KEY: True}
        )).unlink()
        _catalog_sync_send(self.env, payload)
        return result
