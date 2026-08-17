# -*- coding: utf-8 -*-

import logging
from datetime import datetime, date

from odoo import http, fields
from odoo.http import request

from .general import AmoreApiController

_logger = logging.getLogger(__name__)


class ProductsController(AmoreApiController):
    """
    Mobile API controller for product-related endpoints.
    """

    @http.route('/amore/api/events/products', type='http', auth='none', methods=['GET'], csrf=False)
    def get_event_products(self, **kw):
        """
        Return all products that are flagged as event products (is_event=True on product.template).
        Requires API key in Authorization header (Basic <api_key>).
        """
        err = self._check_api_key()
        if err:
            return request.make_json_response(err)

        domain = [
            ('is_event', '=', True),
            ('sale_ok', '=', True),
        ]
        templates = request.env['product.template'].sudo().search(domain)

        today = date.today()
        response_products = []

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

        for template in templates:
            for product in template.product_variant_ids:
                list_price = float(product.list_price or 0.0)
                raw_start_date = getattr(product, 'start_date', False)
                raw_end_date = getattr(product, 'end_date', False)
                start_date = _as_date(raw_start_date)
                end_date = _as_date(raw_end_date)

                sale_date_str = start_date.strftime('%Y-%m-%d') if start_date else None
                expiry_date_str = end_date.strftime('%Y-%m-%d') if end_date else None

                if start_date and end_date:
                    if today < start_date:
                        state = 'upcoming'
                    elif start_date <= today <= end_date:
                        state = 'valid'
                    else:
                        state = 'expired'
                elif end_date:
                    state = 'valid' if today <= end_date else 'expired'
                else:
                    state = 'valid'

                response_products.append({
                    'id': product.id,
                    'product_tmpl_id': template.id,
                    'name': product.name,
                    'product_code': product.default_code or '',
                    'list_price': list_price,
                    'sale_date': sale_date_str,
                    'expiry_date': expiry_date_str,
                    'state': state,
                })

        return request.make_json_response({
            'success': True,
            'products': response_products,
            'total_count': len(response_products),
        })
