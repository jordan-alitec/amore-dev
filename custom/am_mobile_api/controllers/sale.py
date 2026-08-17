# -*- coding: utf-8 -*-

import json
import logging
from datetime import datetime, date

from odoo import http, fields
from odoo.http import request
from odoo.exceptions import ValidationError, UserError

from .general import AmoreApiController

_logger = logging.getLogger(__name__)


class SaleController(AmoreApiController):
    """
    Mobile API controller for sale-related endpoints.
    Endpoints: Get Available Packages, Get Available Products, Create Sales Order,
    Claim Trial Package, Process Payment, Send Invoice.
    """

    def _get_all_branch_product_qty(self, product):
        """Return product on-hand quantity summed across all active companies."""
        total_qty = 0.0
        companies = request.env['res.company'].sudo().search([('active', '=', True)])
        for company in companies:
            product_company = product.with_context(allowed_company_ids=[company.id])
            total_qty += float(getattr(product_company, 'qty_available', 0.0) or 0.0)
        return total_qty

    def _get_product_sale_tax_command(self, product, sale_order):
        """Return the sale order line tax command for a product in the order company."""
        company = sale_order.company_id
        taxes = product.taxes_id
        if company:
            taxes = taxes.filtered(lambda tax: not tax.company_id or tax.company_id == company)
        if taxes and sale_order.fiscal_position_id:
            taxes = sale_order.fiscal_position_id.map_tax(taxes)
        return [(6, 0, taxes.ids)] if taxes else [(5, 0, 0)]

    def _get_mobile_api_pricing_company(self, product):
        """Return the company used for mobile API price display tax computation."""
        if product.company_id:
            return product.company_id

        pricing_company_id = int(
            request.env['ir.config_parameter'].sudo().get_param(
                'am_mobile_api.mobile_api_pricing_company_id', default='0'
            ) or 0
        )
        pricing_company = pricing_company_id and request.env['res.company'].sudo().browse(pricing_company_id)
        if pricing_company and pricing_company.exists():
            return pricing_company

        return request.env['res.company'].sudo().search([], limit=1)

    def _get_mobile_api_price_with_tax(self, product, list_price):
        """Compute mobile API tax-inclusive display price using one pricing company."""
        company = self._get_mobile_api_pricing_company(product)
        currency = company.currency_id if company else request.env['res.currency'].sudo().search([], limit=1)
        taxes = product.taxes_id
        if company:
            taxes = taxes.filtered(lambda tax: not tax.company_id or tax.company_id == company)
        tax_values = taxes.compute_all(
            list_price,
            currency=currency,
            quantity=1.0,
            product=product,
            partner=None,
        )
        return round(float(tax_values['total_included']), 2)

    def _build_payment_mismatch_message(self, sale_order, incoming_amount):
        currency = sale_order.currency_id or sale_order.company_id.currency_id
        amount_total = float(sale_order.amount_total or 0.0)
        amount_untaxed = float(sale_order.amount_untaxed or 0.0)
        amount_tax = float(sale_order.amount_tax or 0.0)
        difference = float(incoming_amount or 0.0) - amount_total

        if currency:
            amount_total = currency.round(amount_total)
            amount_untaxed = currency.round(amount_untaxed)
            amount_tax = currency.round(amount_tax)
            incoming_amount = currency.round(float(incoming_amount or 0.0))
            difference = currency.round(difference)
        else:
            amount_total = round(amount_total, 2)
            amount_untaxed = round(amount_untaxed, 2)
            amount_tax = round(amount_tax, 2)
            incoming_amount = round(float(incoming_amount or 0.0), 2)
            difference = round(difference, 2)

        return (
            "Payment amount does not match the Odoo sale order total.\n"
            f"Sale order amount_total: {amount_total:.2f}\n"
            f"Incoming payment amount: {incoming_amount:.2f}\n"
            f"Untaxed amount: {amount_untaxed:.2f}\n"
            f"Tax amount: {amount_tax:.2f}\n"
            f"Difference: {difference:.2f}"
        )

    def _as_bool(self, value, default=False):
        if value is None:
            return default
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return bool(value)
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in ('1', 'true', 'yes', 'y', 'on'):
                return True
            if normalized in ('0', 'false', 'no', 'n', 'off', ''):
                return False
        return default

    def _get_custom_payment_journal(self, invoice_company, main_payment_method):
        Journal = request.env['account.journal'].sudo()
        company_id = invoice_company.id
        method_lower = (main_payment_method or '').lower()
        if method_lower in ('bank transfer', 'bank'):
            domain = [('type', '=', 'bank')]
        elif method_lower in ('cash', 'cash payment'):
            domain = [('type', '=', 'cash')]
        else:
            domain = [('type', 'in', ['bank', 'cash'])]

        if company_id:
            domain.append(('company_id', '=', company_id))

        journal = Journal.search(domain, limit=1)
        if not journal:
            fallback_domain = [('type', 'in', ['bank', 'cash'])]
            if company_id:
                fallback_domain.append(('company_id', '=', company_id))
            journal = Journal.search(fallback_domain, limit=1)
        return journal

    def _get_default_mobile_payment_journal(self, invoice_company):
        journal = invoice_company.mobile_api_default_payment_journal_id
        if not journal:
            raise ValidationError(
                f"Mobile API default payment journal is not configured for {invoice_company.display_name}"
            )
        if journal.company_id != invoice_company:
            raise ValidationError(
                f"Mobile API default payment journal must belong to {invoice_company.display_name}"
            )
        return journal

    @http.route('/amore/api/sales/packages', type='http', auth='none', methods=['GET'], csrf=False)
    def get_sales_packages(self, **kw):
        err = self._check_api_key()
        if err:
            return request.make_json_response(err)
        package_type = request.params.get('package_type')
        division_param = request.params.get('division')
        product_id = request.params.get('id')

        if not product_id:
            if not package_type:
                return request.make_json_response(self._error_response('package_type is required'))
            if not division_param:
                return request.make_json_response(self._error_response('division is required'))

        domain = [
            ('am_type', '!=', 'other'),
            ('am_type', '=', package_type),
            ('division', '=', division_param),
            ('sale_ok', '=', True),
        ]
        if product_id:
            domain.append(('id', '=', product_id))
        products = request.env['product.product'].sudo().search(domain)

        today = datetime.today().date()
        response_packages = []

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

        for product in products:
            list_price = float(product.list_price or 0.0)
            package_qty = getattr(product, 'package_qty', 0) or 0
            raw_duration = getattr(product, 'duration', 0) or 0
            duration_unit = getattr(product, 'duration_unit', False) or 'day'
            duration_multiplier = {
                'day': 1,
                'week': 7,
                'month': 30,
            }
            duration = int(raw_duration) * duration_multiplier.get(duration_unit, 1)
            division = getattr(product, 'division', '') or ''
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
                    continue
            elif end_date:
                state = 'valid' if today <= end_date else 'expired'
            else:
                state = 'valid'

            days_until_expiry = (end_date - today).days if end_date and today <= end_date else (0 if end_date else None)

            is_purchasable = True
            validation_message = ''
            if start_date and today < start_date:
                is_purchasable = False
                validation_message = 'Package not yet available'
            if end_date and today > end_date:
                is_purchasable = False
                validation_message = 'Package expired'

            price_with_tax = self._get_mobile_api_price_with_tax(product, list_price)

            response_packages.append({
                'id': product.id,
                'name': product.name,
                'product_code': product.default_code,
                'product_description': product.name or '',
                'original_amount': list_price,
                'amount': package_qty,
                'duration': duration,
                'division': division,
                'sale_date': sale_date_str,
                'expiry_date': expiry_date_str,
                'state': state,
                'days_until_expiry': days_until_expiry,
                'usage_percentage': 0.0,
                'is_purchasable': is_purchasable,
                'validation_message': validation_message,
                'price': price_with_tax,
                'total_amount': price_with_tax,
            })

        return request.make_json_response({
            'success': True,
            'packages': response_packages,
            'total_count': len(response_packages)
        })

    @http.route('/amore/api/sales/products', type='http', auth='none', methods=['GET'], csrf=False)
    def get_sales_products(self, **kw):
        """Get storable/consumable products (detailed_type 'product' or 'consu') by division.

        Query params:
            division: required unless id is set — wellness, fitness, or pt.
            id: optional product id (division validation skipped when set).
            branch_code: optional legacy param; ignored. on_hand is summed across all active branches.
        """
        err = self._check_api_key()
        if err:
            return request.make_json_response(err)
        division_param = request.params.get('division')
        product_id = request.params.get('id')

        if not product_id:
            if not division_param:
                return request.make_json_response(self._error_response('division is required'))
            division_param = division_param.strip().lower()
            if division_param not in ('wellness', 'fitness', 'pt'):
                return request.make_json_response(
                    self._error_response('division must be one of: wellness, fitness, pt')
                )

        domain = [
            ('detailed_type', 'in', ['product', 'consu']),
            ('sale_ok', '=', True),
        ]
        if product_id:
            domain.append(('id', '=', int(product_id)))
        else:
            domain.append(('division', '=', division_param))

        products = request.env['product.product'].sudo().search(domain)
        response_products = []

        for product in products:
            list_price = float(product.list_price or 0.0)
            division = getattr(product, 'division', '') or ''
            price_with_tax = self._get_mobile_api_price_with_tax(product, list_price)
            on_hand = self._get_all_branch_product_qty(product)

            response_products.append({
                'id': product.id,
                'name': product.name,
                'product_code': product.default_code or '',
                'product_description': product.description_sale or product.name or '',
                'division': division,
                'price': price_with_tax,
                'on_hand': on_hand,
            })

        return request.make_json_response({
            'success': True,
            'products': response_products,
            'total_count': len(response_products),
        })

    @http.route('/amore/api/sales/create-order', type='json', auth='none', methods=['POST'], csrf=False)
    def create_sales_order(self, **kw):
        """Create a sales order with packages (detailed_type service) and/or products (detailed_type product/consu)."""
        err = self._check_api_key()
        if err:
            return err

        try:
            params = json.loads(request.httprequest.data)
            if not params:
                return self._error_response("No data provided in request body")

            membership_id = params.get('membership_id')
            branch_code_param = params.get('branch_code')
            packages = params.get('packages', [])
            use_loyalty_points = params.get('use_loyalty_points', False)
            loyalty_points_amount = params.get('loyalty_points_amount', 0)
            notes = params.get('notes', '')
            discount_list = params.get('discount') or []
            if not isinstance(discount_list, list):
                return self._error_response("discount must be an array")
            for i, d in enumerate(discount_list):
                if not isinstance(d, dict):
                    return self._error_response(f"discount[{i}] must be an object with description and amount")
                amt = d.get('amount')
                try:
                    amt = float(amt) if amt is not None else 0
                except (TypeError, ValueError):
                    return self._error_response(f"discount[{i}].amount must be a number")
                if amt < 0:
                    return self._error_response(f"discount[{i}].amount must be zero or positive")
                d['_amount'] = amt
                if not d.get('description'):
                    return self._error_response(f"discount[{i}].description is required")

            if not membership_id:
                return self._error_response("membership_id is required")

            packages = packages if isinstance(packages, list) else []
            products = params.get('products', [])
            if not isinstance(products, list):
                return self._error_response("products must be an array")
            if not packages and not products:
                return self._error_response("At least one of packages or products must be non-empty")

            partner = request.env['res.partner'].sudo().search([
                ('membership', '=', membership_id)
            ], limit=1)
            if not partner:
                return self._error_response("Member not found", 404)

            usage_branch_ids = False
            if branch_code_param:
                company = request.env['res.company'].sudo().search([
                    ('company_registry', '=', branch_code_param)
                ], limit=1)
                if not company:
                    return self._error_response(
                        f"Branch not found for branch_code: {branch_code_param}",
                        404
                    )
                company_id = company.id
                usage_branch_ids = [(6, 0, [company_id])]
            else:
                partner_branch_code = partner.home_branch_code or partner.branch_code
                company = partner_branch_code and request.env['res.company'].sudo().search([
                    ('company_registry', '=', partner_branch_code)
                ], limit=1) or False
                if company:
                    company_id = company.id
                    usage_branch_ids = [(6, 0, [company.id])]
                else:
                    default_company = request.env['res.company'].sudo().search([], limit=1)
                    company_id = default_company.id if default_company else False
                    usage_branch_ids = default_company and [(6, 0, [default_company.id])] or False

            order_vals = {
                'partner_id': partner.id,
                'note': notes,
                'state': 'draft',
            }
            if company_id:
                order_vals['company_id'] = company_id

            mobile_api_terminal_id = int(
                request.env['ir.config_parameter'].sudo().get_param(
                    'am_mobile_api.mobile_api_terminal_id', default='0'
                ) or 0
            ) or False
            sale_ctx = {'from_am_mobile_api': True}
            if mobile_api_terminal_id:
                sale_ctx['pos_terminal_id'] = mobile_api_terminal_id
            sale_order = (
                request.env['sale.order']
                .sudo()
                .with_user(request.env.user.id)
                .with_context(**sale_ctx)
                .create(order_vals)
            )

            loyalty_points_used = 0
            order_lines_data = []
            sequence = 10

            for package_data in packages:
                package_id = package_data.get('package_id')
                quantity = package_data.get('quantity', 1)
                package_type = package_data.get('package_type', 'service')

                if not package_id:
                    sale_order.sudo().unlink()
                    return self._error_response("package_id is required for each package")

                product = request.env['product.product'].sudo().browse(package_id)
                if not product.exists():
                    sale_order.sudo().unlink()
                    return self._error_response(f"Package with ID {package_id} not found", 404)
                if product.am_type and package_type and product.am_type != package_type:
                    sale_order.sudo().unlink()
                    return self._error_response(
                        f"Package type mismatch: product is '{product.am_type}' but request specifies '{package_type}'"
                    )

                line_vals = {
                    'order_id': sale_order.id,
                    'sequence': sequence,
                    'product_id': product.id,
                    'product_uom_qty': quantity,
                    'price_unit': product.list_price,
                    'tax_id': self._get_product_sale_tax_command(product, sale_order),
                }
                order_line = request.env['sale.order.line'].sudo().create(line_vals)
                sequence += 10
                order_lines_data.append({
                    'id': order_line.id,
                    'product_id': product.id,
                    'product_code': product.default_code or '',
                    'name': product.name,
                    'product_uom_qty': quantity,
                    'price_unit': float(product.list_price),
                    'price_subtotal': float(product.list_price * quantity),
                })

            for product_data in products:
                product_id = product_data.get('product_id')
                quantity = product_data.get('quantity', 1)
                if not product_id:
                    sale_order.sudo().unlink()
                    return self._error_response("product_id is required for each product")

                product = request.env['product.product'].sudo().browse(int(product_id))
                if not product.exists():
                    sale_order.sudo().unlink()
                    return self._error_response(f"Product with ID {product_id} not found", 404)
                if product.detailed_type not in ('product', 'consu'):
                    sale_order.sudo().unlink()
                    return self._error_response(
                        f"Product {product_id} is not sellable as product (detailed_type={product.detailed_type}). Use packages for service items."
                    )
                try:
                    quantity_float = float(quantity)
                except (TypeError, ValueError):
                    sale_order.sudo().unlink()
                    return self._error_response(f"Product {product_id} quantity must be a number")
                if quantity_float <= 0:
                    sale_order.sudo().unlink()
                    return self._error_response(f"Product {product_id} quantity must be greater than zero")
                on_hand = self._get_all_branch_product_qty(product)
                if on_hand < quantity_float:
                    sale_order.sudo().unlink()
                    return self._error_response(
                        f"Insufficient stock for product {product.default_code or product.id}. "
                        f"Available across all branches: {on_hand}, Requested: {quantity_float}"
                    )

                line_vals = {
                    'order_id': sale_order.id,
                    'sequence': sequence,
                    'product_id': product.id,
                    'product_uom_qty': quantity_float,
                    'price_unit': product.list_price,
                    'tax_id': self._get_product_sale_tax_command(product, sale_order),
                }
                order_line = request.env['sale.order.line'].sudo().create(line_vals)
                sequence += 10
                order_lines_data.append({
                    'id': order_line.id,
                    'product_id': product.id,
                    'product_code': product.default_code or '',
                    'name': product.name,
                    'product_uom_qty': quantity_float,
                    'price_unit': float(product.list_price),
                    'price_subtotal': float(product.list_price * quantity_float),
                })

            # Discount must not exceed order subtotal
            order_subtotal = sum(line.get('price_subtotal', 0) for line in order_lines_data)
            total_discount_requested = sum(d.get('_amount', 0) for d in discount_list)
            if total_discount_requested > order_subtotal:
                sale_order.sudo().unlink()
                return self._error_response(
                    f"Total discount ({total_discount_requested}) cannot exceed order total ({order_subtotal})"
                )

            if discount_list:
                try:
                    discount_product = request.env['sale.order.line'].sudo()._get_discount_product()
                except Exception:
                    discount_product = request.env['product.product'].sudo().browse()
                if not discount_product or not discount_product.exists():
                    sale_order.sudo().unlink()
                    return self._error_response(
                        "Order discount product not configured. Set discount product in Sales settings."
                    )
                for d in discount_list:
                    amount = d.get('_amount', 0)
                    if amount <= 0:
                        continue
                    description = (d.get('description') or '').strip() or 'Less Order Discount'
                    discount_line_vals = {
                        'order_id': sale_order.id,
                        'sequence': sequence,
                        'product_id': discount_product.id,
                        'name': description,
                        'product_uom_qty': 1,
                        'price_unit': -amount,
                        'am_line_type': 'order_discount',
                    }
                    request.env['sale.order.line'].sudo().create(discount_line_vals)
                    sequence += 10

            if use_loyalty_points and loyalty_points_amount > 0:
                conversion_rate = int(request.env['ir.config_parameter'].sudo().get_param('sale.loyalty_conversion_rate', 0))
                if not conversion_rate:
                    sale_order.sudo().unlink()
                    return self._error_response("Loyalty points conversion rate not configured")

                available_points = partner.loyalty_point - partner.reserved_loyalty_point
                if available_points < loyalty_points_amount:
                    sale_order.sudo().unlink()
                    return self._error_response(
                        f"Insufficient loyalty points. Available: {available_points}, Requested: {loyalty_points_amount}"
                    )

                loyalty_discount_amount = loyalty_points_amount / conversion_rate

                loyalty_product_str = request.env['ir.config_parameter'].sudo().get_param('sale.loyalty_use_id')
                if not loyalty_product_str:
                    sale_order.sudo().unlink()
                    return self._error_response("Loyalty points product not configured")

                loyalty_product_id = request.env['product.product'].sudo().browse(int(loyalty_product_str))
                if not loyalty_product_id.exists():
                    sale_order.sudo().unlink()
                    return self._error_response("Loyalty points product not found")

                loyalty_line_vals = {
                    'sequence': sequence,
                    'order_id': sale_order.id,
                    'product_id': loyalty_product_id.id,
                    'name': f'{loyalty_product_id.name}: {loyalty_points_amount} points',
                    'product_uom_qty': 1,
                    'price_unit': -loyalty_discount_amount,
                    'am_line_type': 'loyalty_redemption',
                }
                loyalty_line = request.env['sale.order.line'].sudo().create(loyalty_line_vals)

                loyalty_data = partner._consume_loyalty(loyalty_points_amount)
                if not loyalty_data:
                    sale_order.sudo().unlink()
                    return self._error_response("Failed to consume loyalty points")

                for loyalty_record in loyalty_data:
                    loyalty_id, points_used = loyalty_record
                    usage_vals = {
                        'sale_line_id': loyalty_line.id,
                        'loyalty_id': loyalty_id,
                        'point_used': points_used
                    }
                    request.env['sale.line.loyalty'].sudo().create(usage_vals)

                loyalty_points_used = loyalty_points_amount

            total_amount = sum([pkg_data.get('price_subtotal', 0) for pkg_data in order_lines_data])
            total_discount_applied = sum(d.get('_amount', 0) for d in discount_list)
            if total_discount_applied > 0:
                total_amount -= total_discount_applied
            if use_loyalty_points and loyalty_points_amount > 0:
                conversion_rate = int(request.env['ir.config_parameter'].sudo().get_param('sale.loyalty_conversion_rate', 1))
                loyalty_discount = loyalty_points_amount / conversion_rate
                total_amount -= loyalty_discount

            # Use Odoo's computed totals (tax included) from the sale order
            # sale_order.sudo().action_confirm()
            final_amount = float(sale_order.amount_total or 0.0)
            payment_required = final_amount > 0
            return {
                'success': True,
                'order': {
                    'id': sale_order.id,
                    'name': sale_order.name,
                    'partner_id': partner.id,
                    'membership': partner.membership,
                    'date_order': sale_order.date_order.strftime('%Y-%m-%dT%H:%M:%S') if sale_order.date_order else None,
                    'amount_total': final_amount,
                    'state': sale_order.state,
                    'order_line': order_lines_data,
                },
                'order_reference': sale_order.name,
                'total_amount': float(sale_order.amount_total or 0.0),
                'order_discount_applied': total_discount_applied,
                'loyalty_points_used': loyalty_points_used,
                'final_amount': final_amount,
                'payment_required': payment_required,
                'message': 'Sale order created successfully'
            }

        except ValueError as e:
            return self._error_response(f"Invalid input: {str(e)}")
        except Exception as e:
            _logger.error("Sales order creation failed: %s", str(e), exc_info=True)
            return self._error_response(f"Failed to create sales order: {str(e)}", 500)

    @http.route('/amore/api/sales/process-payment', type='json', auth='none', methods=['POST'], csrf=False)
    def process_payment(self, **kw):
        """
        Process payment for a sales order.
        Expected JSON body:
        {
          "order_id": 12345,               # Preferred: sale.order id (integer)
                                           # Backward compatible: sale.order name (string)
          "membership_id": "MEM001",       # Member's membership
          "is_custom_payment": false,      # Optional, defaults to false
          "payments": [
            {
              "amount": 300.0,
              "payment_category": "Membership Fee",
              "payment_method": "Bank Transfer",  # Used to pick journal
              "approval_code": "AP1234567890",
              "reference": "TRX1234567890123456"
            }
          ]
        }
        """
        err = self._check_api_key()
        if err:
            return err

        try:
            params = json.loads(request.httprequest.data)
            if not params:
                return self._error_response("No data provided in request body")

            order_ref = params.get('order_id')
            membership_id = params.get('membership_id')
            is_custom_payment = self._as_bool(params.get('is_custom_payment'), default=False)
            payments = params.get('payments') or []

            if not order_ref:
                return self._error_response("order_id is required")
            if not membership_id:
                return self._error_response("membership_id is required")
            if not isinstance(payments, list) or not payments:
                return self._error_response("payments must be a non-empty array")

            # Validate payments and compute total amount
            total_payment_amount = 0.0
            main_reference = None
            main_payment_method = None
            for i, p in enumerate(payments):
                if not isinstance(p, dict):
                    return self._error_response(f"payments[{i}] must be an object")
                amount = p.get('amount')
                try:
                    amount = float(amount)
                except (TypeError, ValueError):
                    return self._error_response(f"payments[{i}].amount must be a number")
                if amount <= 0:
                    return self._error_response(f"payments[{i}].amount must be greater than zero")
                total_payment_amount += amount
                if main_reference is None:
                    main_reference = p.get('reference') or p.get('approval_code') or str(order_ref)
                if main_payment_method is None:
                    main_payment_method = (p.get('payment_method') or '').strip()

            if total_payment_amount <= 0:
                return self._error_response("Total payment amount must be greater than zero")

            # Get member and validate
            partner = request.env['res.partner'].sudo().search([
                ('membership', '=', membership_id)
            ], limit=1)
            if not partner:
                return self._error_response("Member not found", 404)

            # Locate sale order by id (preferred) or by name (backward compatibility), always scoped by member
            sale_order_domain = [('partner_id', '=', partner.id)]
            sale_order = False
            try:
                order_id_int = int(order_ref)
            except (TypeError, ValueError):
                order_id_int = 0
            if order_id_int > 0:
                sale_order = request.env['sale.order'].sudo().search(
                    sale_order_domain + [('id', '=', order_id_int)],
                    limit=1,
                )
            if not sale_order:
                sale_order = request.env['sale.order'].sudo().search(
                    sale_order_domain + [('name', '=', str(order_ref))],
                    limit=1,
                )
            if not sale_order:
                return self._error_response("Sales order not found for given order_id and membership_id", 404)

            expected_total = float(sale_order.amount_total or 0.0)
            currency = sale_order.currency_id or sale_order.company_id.currency_id
            if currency:
                expected_total = currency.round(expected_total)
                incoming_total = currency.round(total_payment_amount)
            else:
                expected_total = round(expected_total, 2)
                incoming_total = round(total_payment_amount, 2)

            if incoming_total != expected_total:
                mismatch_message = self._build_payment_mismatch_message(sale_order, incoming_total)
                _logger.warning(
                    "Payment total mismatch for sale order %s (%s): %s",
                    sale_order.id,
                    sale_order.name,
                    mismatch_message.replace("\n", " | "),
                )
                raise ValidationError(mismatch_message)

            # Ensure order is confirmed
            if sale_order.state in ('draft', 'sent'):
                sale_order.sudo().action_confirm()

            # Create invoice if none exists yet
            invoices = sale_order.sudo().invoice_ids.filtered(lambda m: m.move_type == 'out_invoice')
            if not invoices:
                invoices = sale_order.sudo()._create_invoices()
                invoices = invoices.filtered(lambda m: m.move_type == 'out_invoice')

            if not invoices:
                return self._error_response("No invoice could be created for this order", 500)

            # Use the first customer invoice for payment
            invoice = invoices[0]
            if invoice.state == 'draft':
                invoice.sudo().action_post()

            # Determine journal based on custom-payment flag and invoice company
            if is_custom_payment:
                journal = self._get_custom_payment_journal(invoice.company_id, main_payment_method)
            else:
                journal = self._get_default_mobile_payment_journal(invoice.company_id)
            if not journal:
                return self._error_response("No suitable journal found for registering payment", 500)

            # Ensure journal has an inbound payment method line
            payment_method_line = journal.inbound_payment_method_line_ids[:1]
            if not payment_method_line:
                return self._error_response("Selected journal has no inbound payment methods configured", 500)

            # Register the payment on the invoice
            payment_ctx = {
                'active_model': 'account.move',
                'active_ids': invoice.ids,
                'from_am_mobile_api': True,
            }
            if sale_order.terminal_id:
                payment_ctx['pos_terminal_id'] = sale_order.terminal_id.id
            else:
                mobile_api_terminal_id = int(
                    request.env['ir.config_parameter'].sudo().get_param(
                        'am_mobile_api.mobile_api_terminal_id', default='0'
                    ) or 0
                ) or False
                if mobile_api_terminal_id:
                    payment_ctx['pos_terminal_id'] = mobile_api_terminal_id
            register_env = request.env['account.payment.register'].with_context(
                **payment_ctx,
            ).sudo()

            register_vals = {
                'amount': total_payment_amount,
                'payment_date': fields.Date.today(),
                'journal_id': journal.id,
                'communication': main_reference or invoice.name,
                'payment_method_line_id': payment_method_line.id,
            }
            payment_register = register_env.create(register_vals)
            payments_created = payment_register._create_payments()

            invoice.invalidate_cache()
            invoice_residual = float(invoice.amount_residual)
            payment_status = 'completed' if invoice_residual <= 0.0001 else 'partial'

            return {
                "success": True,
                "payment_status": payment_status,
                "order_status": sale_order.state,
                "order_id": sale_order.id,
                "order_name": sale_order.name,
                "invoice_id": invoice.id,
                "invoice_name": invoice.name,
                "total_paid": total_payment_amount,
                "remaining_amount": invoice_residual,
                "payments_created": payments_created.ids if payments_created else [],
                "message": "Payment processed successfully",
            }

        except ValueError as e:
            return self._error_response(f"Invalid input: {str(e)}")
        except (ValidationError, UserError) as e:
            return self._error_response(str(e))
        except Exception as e:
            _logger.error("Payment processing failed: %s", str(e), exc_info=True)
            return self._error_response(f"Failed to process payment: {str(e)}", 500)

    @http.route('/amore/api/sales/send-invoice', type='json', auth='none', methods=['POST'], csrf=False)
    def send_invoice(self, **kw):
        err = self._check_api_key()
        if err:
            return err
        return {"success": True, "message": "Invoice sent successfully"}

    @http.route('/amore/api/sales/get-delivery-status', type='json', auth='none', methods=['POST'], csrf=False)
    def get_delivery_status(self, **kw):
        """Get delivery order status for a sale order by order_id."""
        err = self._check_api_key()
        if err:
            return err

        try:
            params = json.loads(request.httprequest.data)
            if not params:
                return self._error_response("No data provided in request body")

            order_ref = params.get('order_id')
            if not order_ref:
                return self._error_response("order_id is required")

            sale_order = False
            try:
                order_id_int = int(order_ref)
            except (TypeError, ValueError):
                order_id_int = 0

            if order_id_int > 0:
                sale_order = request.env['sale.order'].sudo().search([('id', '=', order_id_int)], limit=1)
            if not sale_order:
                sale_order = request.env['sale.order'].sudo().search([('name', '=', str(order_ref))], limit=1)

            if not sale_order:
                return self._error_response("Sales order not found", 404)

            pickings = sale_order.sudo().picking_ids.filtered(
                lambda p: p.picking_type_code == 'outgoing'
            )
            if not pickings:
                return {
                    "success": True,
                    "order_id": sale_order.id,
                    "order_name": sale_order.name,
                    "has_delivery_order": False,
                    "delivery_orders": [],
                }

            delivery_orders = []
            for picking in pickings.sorted(key=lambda p: (p.scheduled_date or fields.Datetime.now(), p.id)):
                if picking.state == 'done':
                    delivery_state = 'completed'
                elif picking.state == 'cancel':
                    delivery_state = 'cancelled'
                else:
                    delivery_state = 'pending'
                delivery_orders.append({
                    "name": picking.name,
                    "state": delivery_state,
                })

            return {
                "success": True,
                "order_id": sale_order.id,
                "order_name": sale_order.name,
                "has_delivery_order": True,
                "delivery_orders": delivery_orders,
            }
        except ValueError as e:
            return self._error_response(f"Invalid input: {str(e)}")
        except Exception as e:
            _logger.error("Failed to get delivery status: %s", str(e), exc_info=True)
            return self._error_response(f"Failed to get delivery status: {str(e)}", 500)

    @http.route('/amore/api/claim-trial-package', type='json', auth='none', methods=['POST'], csrf=False)
    def claim_trial_package(self, **kw):
        """Claim a trial package for a member. Request body: membership_id, package_id."""
        err = self._check_api_key()
        if err:
            return err

        try:
            params = json.loads(request.httprequest.data)
            if not params:
                return self._error_response("No data provided in request body")

            membership_id = params.get('membership_id')
            package_id = params.get('package_id')

            if not membership_id:
                return self._error_response("membership_id is required")
            if not package_id:
                return self._error_response("package_id is required")

            try:
                partner = self._get_partner_by_membership(membership_id)
            except ValidationError as e:
                return self._error_response(str(e), 404)

            product = request.env['product.product'].sudo().browse(int(package_id))
            if not product.exists():
                return self._error_response(f"Package with ID {package_id} not found", 404)

            template = product.product_tmpl_id
            if not template.exists():
                return self._error_response("Product template not found", 404)

            package = template.sudo().claim_trial_package_for_partner(partner, product_variant=product)

            package_type = 'service' if package._name == 'service.package' else 'credit'
            return {
                'success': True,
                'message': 'Trial package claimed successfully',
                'package': {
                    'id': package.id,
                    'type': package_type,
                    'reference': package.name,
                    'member': membership_id,
                },
            }
        except (ValidationError, UserError) as e:
            return self._error_response(str(e), 400)
        except ValueError as e:
            return self._error_response(f"Invalid input: {str(e)}")
        except Exception as e:
            _logger.error("Trial package claim failed: %s", str(e), exc_info=True)
            return self._error_response(f"Failed to claim trial package: {str(e)}", 500)
