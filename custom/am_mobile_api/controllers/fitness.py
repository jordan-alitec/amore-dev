# -*- coding: utf-8 -*-

import base64
import io
import json
import logging
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta

from odoo import http, fields
from odoo.http import request
from odoo.exceptions import ValidationError, UserError, AccessError
from .general import AmoreApiController
from odoo.addons.am_fitness.models.class_booking import _get_booking_date_for_package_validation

_logger = logging.getLogger(__name__)


class AmoreFitnessApiController(AmoreApiController):
    """
    Fitness API Controller for Amore Mobile API
    Implements fitness-related endpoints as specified in the API documentation
    """

    def _success_response(self, data=None, message="Success"):
        response = {
            'success': True,
            'message': message,
            'timestamp': datetime.now().timestamp()
        }
        if data:
            response.update(data)
        return response

    def _error_response(self, message, code=400):
        return {
            'success': False,
            'error': message,
            'code': code,
            'timestamp': datetime.now().timestamp()
        }

    def _log_request(self, api_key_id, endpoint, method, status_code, 
                    success=True, error_message=None, response_time_ms=0):
        """Log API request"""
        try:
            request.env['api.request.log'].sudo().log_request(
                api_key_id=api_key_id,
                endpoint=endpoint,
                method=method,
                status_code=status_code,
                response_time_ms=response_time_ms,
                success=success,
                error_message=error_message,
                request_ip=request.httprequest.remote_addr,
                user_agent=request.httprequest.headers.get('User-Agent'),
                request_data=json.dumps(request.jsonrequest) if request.jsonrequest else None
            )
        except Exception as e:
            _logger.error(f"Failed to log API request: {e}")

    def _get_partner_by_membership(self, membership_id):
        """Get partner by membership ID"""
        partner = request.env['res.partner'].sudo().search([
            ('membership', '=', membership_id)
        ], limit=1)
        
        if not partner:
            raise ValidationError(f"Member with ID {membership_id} not found")
        
        return partner

    def _format_fitness_class(self, class_schedule):
        """Format fitness class data for API response"""
        return {
            'id': class_schedule.id,
            'class_name': class_schedule.class_id.name if class_schedule.class_id else '',
            'instructor_name': class_schedule.instructor_name,
            'instructor_code':  f"{class_schedule.replacement_instructor_id.short_code} (R)" if class_schedule.replacement_instructor_id else f"{class_schedule.instructor_id.short_code}",
            'studio_name': class_schedule.studio_id.name if class_schedule.studio_id else '',
            'studio_id': class_schedule.studio_id.id if class_schedule.studio_id else None,
            'branch_id': class_schedule.company_id.id if class_schedule.company_id else None,
            'branch_name': class_schedule.company_id.name if class_schedule.company_id else '',
            'start_datetime': class_schedule.start_datetime.strftime('%Y-%m-%dT%H:%M:%S') if class_schedule.start_datetime else None,
            'end_datetime': class_schedule.end_datetime.strftime('%Y-%m-%dT%H:%M:%S') if class_schedule.end_datetime else None,
            'class_limit': class_schedule.class_limit or 0,
            'api_booking_limit': class_schedule.booking_limit or 0,
            'booked_count': len(class_schedule.booking_ids_active_no_cancel.filtered(lambda b: b.state in ['booked', 'show_up'])),
            'available': class_schedule.available or 0,
            'state': class_schedule.state,
            'difficulty_level': 'all_levels',  # Default value, can be enhanced
            'class_category': class_schedule.class_id.name if class_schedule.class_id else '',
            'class_description': class_schedule.class_id.name if class_schedule.class_id else '',
            'studio_spots': {
                'total_spots': class_schedule.studio_id.spot_max if class_schedule.studio_id else 0,
                'booked_spots': [b.spot for b in class_schedule.booking_ids_active_no_cancel.filtered(lambda b: not b.spot or b.spot == 0)]
            },
            'created_at': class_schedule.create_date.strftime('%Y-%m-%dT%H:%M:%S') if class_schedule.create_date else None,
            'updated_at': class_schedule.write_date.strftime('%Y-%m-%dT%H:%M:%S') if class_schedule.write_date else None
        }

    def _format_class_booking(self, booking):
        """Format class booking data for API response"""
        return {
            'id': booking.id,
            'class_schedule_id': booking.class_schedule_id.id,
            'class_name': booking.class_schedule_id.class_id.name if booking.class_schedule_id and booking.class_schedule_id.class_id else '',
            'instructor_name': booking.class_schedule_id.instructor_id.name if booking.class_schedule_id and booking.class_schedule_id.instructor_id else '',
            'start_datetime': booking.class_start_datetime.strftime('%Y-%m-%dT%H:%M:%S') if booking.class_start_datetime else None,
            'end_datetime': booking.class_end_datetime.strftime('%Y-%m-%dT%H:%M:%S') if booking.class_end_datetime else None,
            'state': booking.state,
            'spot': booking.spot
        }

    def _format_waiting_list_booking(self, booking, position):
        """Format a waiting-list booking with queue position for API response"""
        return {
            'waiting_no': getattr(booking, 'index', position),
            'member_name': booking.partner_id.name if booking.partner_id else '',
        }

    def _format_service_package(self, package):
        """Format service package data for API response"""
        return {
            'id': package.id,
            'name': package.name,
            'product_code': package.product_id.default_code if package.product_id else '',
            'product_description': package.product_id.name if package.product_id else '',
            'division': package.division or 'fitness',
            'is_sharing': False,  # Default value, can be enhanced
            'state': package.state,
            'available_for_booking': package.available_for_booking or 0,
            'quantity_used': package.qty - (package.available_for_booking or 0)
        }

    def _format_credit_package(self, package):
        """Format credit package data for API response"""
        return {
            'id': package.id,
            'name': package.name,
            'product_code': package.product_id.default_code if package.product_id else '',
            'product_description': package.product_id.name if package.product_id else '',
            'division': package.division or 'fitness',
            'sale_date': package.sale_date.strftime('%Y-%m-%d') if package.sale_date else None,
            'start_date': package.start_date.strftime('%Y-%m-%d') if package.start_date else None,
            'expiry_date': package.expiry_date.strftime('%Y-%m-%d') if package.expiry_date else None,
            'is_sharing': False,  # Default value, can be enhanced
            'state': package.state,
            'available_for_booking': package.amount or 0,
            'quantity_used': (package.original_amount or 0) - (package.amount or 0)
        }

    # ============================================================================
    # MEMBER FITNESS ENDPOINTS
    # ============================================================================

    @http.route(['/amore/api/qr/generate', '/amore/api/kiosk/qr-token/issue'], type='json', auth='none', methods=['POST'], csrf=False)
    def issue_kiosk_qr_token(self, **post):
        """
        Issue a short-lived kiosk QR token for mobile app.

        Request JSON body:
        {
            "membership_id": "NMC107795",
            "longitude": 103.73981,          # optional but recommended
            "latitude": 1.334743,            # optional but recommended
            "branch_code": "AM_CENTRAL"      # optional metadata
        }

        Response:
        {
            "success": true,
            "token": "kq.xxxxx"
        }
        """
        err = self._check_api_key()
        if err:
            return err

        try:
            params = json.loads(request.httprequest.data)
            if not params:
                return self._error_response("No data provided in request body")

            membership_id = params.get("membership_id")
            if not membership_id:
                return self._error_response("membership_id is required")

            partner = self._get_partner_by_membership(membership_id)

            # Build payload similar to existing decrypted structure
            now = fields.Datetime.now()
            time_generated = now.strftime("%Y-%m-%d %H:%M:%S")

            longitude = params.get("longitude")
            latitude = params.get("latitude")

            try:
                longitude_val = float(longitude) if longitude is not None else None
                latitude_val = float(latitude) if latitude is not None else None
            except (TypeError, ValueError):
                return self._error_response("Invalid longitude/latitude format")

            payload = {
                "member_id": partner.membership or membership_id,
                "time_generated": time_generated,
                "longitude": longitude_val,
                "latitude": latitude_val,
                "branch_code": params.get("branch_code"),
            }

            token_result = request.env["res.partner"].sudo().kiosk_create_qr_token(payload)
            if not token_result.get("success"):
                return self._error_response(token_result.get("error") or "Failed to issue QR token", 500)

            return {
                "success": True,
                "token": token_result.get("token"),
            }
        except ValidationError as e:
            return self._error_response(str(e), 404)
        except Exception as e:
            _logger.error("Failed to issue kiosk QR token: %s", str(e))
            return self._error_response("Failed to issue kiosk QR token", 500)

    @http.route('/amore/api/members/packages', type='http', auth='none', methods=['GET'], csrf=False)
    def get_member_packages(self, **kw):
        """
        Get all packages available to member.
        membership_id must be provided as a query parameter.
        """
        try:
            # Get membership ID from query params
            membership_id = kw.get('membership_id')
            if not membership_id:
                return request.make_json_response(self._error_response("membership_id is required"))
            
            # Get optional filter parameters
            package_type = kw.get('package_type', 'all')
            division = kw.get('division', 'all')
            state = kw.get('state', 'valid')
            
            # Get member
            partner = self._get_partner_by_membership(membership_id)
            
            # Build domain for service packages
            service_domain = [('partner_id', '=', partner.id)]
            if division != 'all':
                service_domain.append(('division', '=', division))
            if state != 'all':
                service_domain.append(('state', '=', state))
            
            # Get service packages
            service_packages = request.env['service.package'].sudo().search(service_domain)
            service_packages_data = [self._format_service_package(pkg) for pkg in service_packages]
            
            # Build domain for credit packages
            credit_domain = [('partner_id', '=', partner.id)]
            if division != 'all':
                credit_domain.append(('division', '=', division))
            if state != 'all':
                credit_domain.append(('state', '=', state))
            
            # Get credit packages
            credit_packages = request.env['credit.package'].sudo().search(credit_domain)
            credit_packages_data = [self._format_credit_package(pkg) for pkg in credit_packages]
            
            # Calculate summary
            total_service_packages = len(service_packages)
            total_credit_packages = len(credit_packages)
            active_service_packages = len(service_packages.filtered(lambda p: p.state == 'valid'))
            active_credit_packages = len(credit_packages.filtered(lambda p: p.state == 'valid'))
            
            total_remaining_sessions = sum(pkg.available_for_booking for pkg in service_packages if pkg.state == 'valid')
            total_remaining_credits = sum(pkg.available_for_booking for pkg in credit_packages if pkg.state == 'valid')
            
            # Calculate expiring soon (within 30 days)
            today = fields.Date.today()
            expiring_soon = 0
            for pkg in service_packages + credit_packages:
                if pkg.expiry_date and pkg.state == 'valid':
                    days_until_expiry = (pkg.expiry_date - today).days
                    if 0 <= days_until_expiry <= 30:
                        expiring_soon += 1
            
            return request.make_json_response({
                'success': True,
                'member': {
                    'id': partner.id,
                    'membership': partner.membership,
                    'name': partner.name
                },
                'service_packages': service_packages_data,
                'credit_packages': credit_packages_data,
                'summary': {
                    'total_service_packages': total_service_packages,
                    'total_credit_packages': total_credit_packages,
                    'active_service_packages': active_service_packages,
                    'active_credit_packages': active_credit_packages,
                    'total_remaining_sessions': total_remaining_sessions,
                    'total_remaining_credits': total_remaining_credits,
                    'expiring_soon': expiring_soon
                }
            })
            
        except ValidationError as e:
            return request.make_json_response(self._error_response(str(e), 404))
        except Exception as e:
            _logger.error(f"Failed to get member packages: {str(e)}")
            return request.make_json_response(self._error_response(f"Failed to get member packages: {str(e)}", 500))

    def _mimetype_for_extension(self, ext):
        """Return mimetype for common file extensions (PDF, images)."""
        ext = (ext or '').lower().lstrip('.')
        mimetypes = {
            'pdf': 'application/pdf',
            'jpg': 'image/jpeg',
            'jpeg': 'image/jpeg',
            'png': 'image/png',
            'gif': 'image/gif',
            'webp': 'image/webp',
            'heic': 'image/heic',
            'heif': 'image/heif',
        }
        return mimetypes.get(ext, 'application/octet-stream')

    def _normalize_attachment_base64(self, data_b64):
        """Strip data-URI prefixes and return a clean base64 payload."""
        if not data_b64:
            return data_b64
        if isinstance(data_b64, bytes):
            data_b64 = data_b64.decode('utf-8')
        data_b64 = data_b64.strip()
        if data_b64.startswith('data:') and 'base64,' in data_b64:
            data_b64 = data_b64.split('base64,', 1)[1]
        return data_b64

    def _convert_heic_attachment_to_png(self, data_b64, filename, ext):
        """Convert HEIC/HEIF payloads to PNG when supported; otherwise keep raw."""
        ext = (ext or '').lower().lstrip('.')
        if ext not in ('heic', 'heif'):
            return data_b64, filename, ext

        try:
            try:
                from pillow_heif import register_heif_opener
                register_heif_opener()
            except Exception:
                pass

            from PIL import Image

            raw = base64.b64decode(data_b64)
            with Image.open(io.BytesIO(raw)) as image:
                output = io.BytesIO()
                image.save(output, format='PNG')
            png_b64 = base64.b64encode(output.getvalue()).decode('ascii')
            if filename and '.' in filename:
                filename = f"{filename.rsplit('.', 1)[0]}.png"
            elif filename:
                filename = f"{filename}.png"
            return png_b64, filename, 'png'
        except Exception as exc:
            _logger.warning("Unable to convert HEIC package-extension attachment to PNG; keeping raw file: %s", exc)
            return data_b64, filename, ext

    @http.route('/amore/api/package-extension/allowed-packages', type='http', auth='none', methods=['GET'], csrf=False)
    def get_allowed_extension_packages(self, **kw):
        """
        Return service packages that are currently allowed for extension.
        Query params:
            membership_id (required): Member's membership ID
        """
        try:
            membership_id = kw.get('membership_id')
            if not membership_id:
                return request.make_json_response(self._error_response("membership_id is required"), status=400)

            partner = self._get_partner_by_membership(membership_id)
            today = fields.Date.today()
            package_domain = [
                ('partner_id', '=', partner.id),
                ('division', 'in', ['fitness', 'pt']),
                ('state', 'in', ['valid', 'extended','done','expired']),
                ('not_extendable', '=', False),
                ('product_id.is_trial', '=', False),
                ('qty', '>', 0),
            ]

            packages = request.env['service.package'].sudo().search(package_domain, order='extended_date asc')
            if not packages:
                return request.make_json_response(
                    self._error_response("No active package allowed to extend", 404),
                    status=404,
                )

            payload = []
            for pkg in packages:
                payload.append({
                    'service_package_id': pkg.id,
                    'name': pkg.name,
                    'product_id': pkg.product_id.id if pkg.product_id else None,
                    'product_name': pkg.product_id.name if pkg.product_id else None,
                    'state': pkg.state,
                    'start_date': fields.Date.to_string(pkg.start_date) if pkg.start_date else None,
                    'extended_date': fields.Date.to_string(pkg.extended_date) if pkg.extended_date else None,
                    'remaining_qty': pkg.qty,
                })

            return request.make_json_response({
                'success': True,
                'member': {
                    'id': partner.id,
                    'membership': partner.membership,
                    'name': partner.name,
                },
                'allowed_packages': payload,
                'total_count': len(payload),
            }, status=200)
        except ValidationError as e:
            return request.make_json_response(self._error_response(str(e), 404), status=404)
        except Exception as e:
            _logger.error("Failed to get allowed extension packages: %s", str(e))
            return request.make_json_response(
                self._error_response("Failed to get allowed extension packages: %s" % str(e), 500),
                status=500,
            )

    @http.route('/amore/api/package-extension/create', type='json', auth='none', methods=['POST'], csrf=False)
    def create_package_extension_request(self, **post):
        """
        Create a package extension request from the mobile app (type: mobile_request).
        The package to extend is determined by Odoo at approval/execution (e.g. current gym package).
        Attachments are added to the chatter (attachment_ids), not the binary field.
        Request body:
            membership_id (required): Member's membership ID
            service_package_id (required): Active service package selected from /package-extension/allowed-packages
            missed_period_date_start (required): Start date of missed period (YYYY-MM-DD)
            missed_period_date_end (required): End date of missed period (YYYY-MM-DD)
            reason (required): Reason for the extension request
            attachment_base64 (optional): Base64-encoded file (PDF or image) – single-file legacy input
            attachment_filename (optional): Filename with extension, e.g. "medical.pdf" or "photo.jpg"
            file_extension (optional): If no filename given, use this for type: "pdf", "jpg", "jpeg", "png", "gif", "webp"
            attachments (optional): Array of objects for multiple files, each:
                {
                  "attachment_base64": "...",
                  "attachment_filename": "file1.jpg",    # optional
                  "file_extension": "jpg"                # used when no filename
                }
        """
        try:
            params = json.loads(request.httprequest.data)
            if not params:
                return self._error_response("No data provided in request body")

            membership_id = params.get('membership_id')
            service_package_id = params.get('service_package_id')
            date_start_str = params.get('missed_period_date_start')
            date_end_str = params.get('missed_period_date_end')
            reason = (params.get('reason') or '').strip()
            attachment_base64 = params.get('attachment_base64')
            attachment_filename = params.get('attachment_filename') or ''
            file_extension = (params.get('file_extension') or '').strip().lstrip('.').lower()
            attachments = params.get('attachments') or []

            if not membership_id:
                return self._error_response("membership_id is required")
            if not service_package_id:
                return self._error_response("service_package_id is required")
            if not date_start_str:
                return self._error_response("missed_period_date_start is required")
            if not date_end_str:
                return self._error_response("missed_period_date_end is required")
            if not reason:
                return self._error_response("reason is required")

            if attachment_base64 and not attachment_filename and not file_extension:
                return self._error_response(
                    "When attachment_base64 is provided, specify attachment_filename (e.g. medical.pdf, photo.jpg) "
                    "or file_extension (e.g. pdf, jpg, png)"
                )

            try:
                missed_period_date_start = fields.Date.from_string(date_start_str)
            except (TypeError, ValueError):
                return self._error_response("missed_period_date_start must be YYYY-MM-DD")
            try:
                missed_period_date_end = fields.Date.from_string(date_end_str)
            except (TypeError, ValueError):
                return self._error_response("missed_period_date_end must be YYYY-MM-DD")

            if missed_period_date_start > missed_period_date_end:
                return self._error_response("missed_period_date_start must be before or equal to missed_period_date_end")


            if missed_period_date_start < fields.Date.today() - timedelta(days=30):
                return self._error_response("missed_period_date_start must be within the last 30 days from today")

            partner = self._get_partner_by_membership(membership_id)
            try:
                service_package_id = int(service_package_id)
            except (TypeError, ValueError):
                return self._error_response("service_package_id must be an integer")

            today = fields.Date.today()
            active_package = request.env['service.package'].sudo().search([
                ('id', '=', service_package_id),
                ('partner_id', '=', partner.id),
                ('division', '=', 'fitness'),
                ('state', 'in', ['valid', 'extended','expired','done']),
                ('not_extendable', '=', False),
                ('product_id.is_trial', '=', False),
                ('qty', '>', 0),
            ], limit=1)
            if not active_package:
                return self._error_response("No active package allowed to extend")

            overlap_domain = [
                ('partner_id', '=', partner.id),
                ('service_package_id', '=', active_package.id),
                ('state', '=', 'new'),
                ('missed_period_date_start', '<=', missed_period_date_end),
                ('missed_period_date_end', '>=', missed_period_date_start),
            ]
            overlap_extension = request.env['package.extension'].sudo().search(overlap_domain, limit=1)
            if overlap_extension:
                return self._error_response(
                    "Overlapping extension request already pending for the same package and date range"
                )

            missed_duration = (missed_period_date_end - missed_period_date_start).days + 1

       
            if missed_duration < 5:
                return self._error_response("Extension request must cover more than 5 days of missed period")
            partner_branch_code = partner.home_branch_code or partner.branch_code
            branch_company = partner_branch_code and request.env['res.company'].sudo().search([
                ('company_registry', '=', partner_branch_code)
            ], limit=1) or partner.company_id

            vals = {
                'partner_id': partner.id,
                'package_type': 'service',
                'service_package_id': active_package.id,
                'extension_type': 'mobile_request',
                'missed_period_date_start': missed_period_date_start,
                'missed_period_date_end': missed_period_date_end,
                'duration': missed_duration,
                'company_id': branch_company.id,
                'duration_unit': 'day',
                'reason': reason,
                'state': 'new',
            }

            extension = request.env['package.extension'].sudo().create(vals)

            # Collect all attachments from legacy single-file fields and new attachments list
            attachment_ids = []

            def _create_attachment_from_payload(data_b64, filename, ext_hint):
                if not data_b64:
                    return None
                data_b64 = self._normalize_attachment_base64(data_b64)
                if filename:
                    name = filename
                    ext = name.rsplit('.', 1)[-1] if '.' in name else ''
                else:
                    ext = (ext_hint or 'pdf') or 'pdf'
                    membership_safe = (partner.membership or str(partner.id)).replace(' ', '_')
                    today_str = fields.Date.to_string(fields.Date.today())
                    name = 'package_extension_%s_%s.%s' % (membership_safe, today_str, ext)
                data_b64, name, ext = self._convert_heic_attachment_to_png(data_b64, name, ext)
                mimetype = self._mimetype_for_extension(ext)
                attachment = request.env['ir.attachment'].sudo().create({
                    'name': name,
                    'type': 'binary',
                    'datas': data_b64,
                    'res_model': 'package.extension',
                    'res_id': extension.id,
                    'mimetype': mimetype,
                })
                return attachment.id

            # Legacy single attachment support
            if attachment_base64:
                att_id = _create_attachment_from_payload(attachment_base64, attachment_filename, file_extension)
                if att_id:
                    attachment_ids.append(att_id)

            # New multiple attachments support
            if isinstance(attachments, list):
                for idx, att in enumerate(attachments):
                    if not isinstance(att, dict):
                        continue
                    data_b64 = att.get('attachment_base64')
                    fname = att.get('attachment_filename') or ''
                    ext_hint = (att.get('file_extension') or '').strip().lstrip('.').lower()
                    if not data_b64:
                        continue
                    att_id = _create_attachment_from_payload(data_b64, fname, ext_hint or file_extension)
                    if att_id:
                        attachment_ids.append(att_id)

            if attachment_ids:
                # Post in chatter as Mobile Bot user to avoid public/anonymous user issues
                mobile_bot = request.env.ref('am_mobile_api.user_mobile_bot', raise_if_not_found=False)
                if mobile_bot:
                    extension.with_user(mobile_bot).message_post(
                        body='Attachment(s) from mobile extension request',
                        attachment_ids=attachment_ids,
                    )
            return self._success_response(
                data={
                    'extension': {
                        'id': extension.id,
                        'state': extension.state,
                        'extension_type': extension.extension_type,
                        'reason': extension.reason,
                    },
                },
                message='Package extension request created successfully',
            )
        except ValidationError as e:
            return self._error_response(str(e), 404)
        except Exception as e:
            _logger.error("Create package extension request failed: %s", str(e), exc_info=True)
            return self._error_response("Create package extension request failed: %s" % str(e), 500)

    # ============================================================================
    # FITNESS CLASS ENDPOINTS
    # ============================================================================

    @http.route('/amore/api/fitness-classes', type='http', auth='none', methods=['GET'], csrf=False)
    def get_fitness_classes(self, **kw):
        """
        Search and filter fitness classes with comprehensive filtering options.
        Supports filtering by date range, branch, instructor, class type, and availability.
        Results are sorted by start time by default.
        """
        try:
            # Extract and validate required parameters
            date_from = kw.get('date_from')
            
            if not date_from:
                return request.make_json_response(self._error_response("date_from is required parameters", 400))
            
            # Parse dates
            try:
                date_from_dt = datetime.strptime(date_from, '%Y-%m-%d')
            except ValueError:
                return request.make_json_response(self._error_response("Invalid date format. Use YYYY-MM-DD", 400))
            
            # Validate date_from: must be today or after today
            today = datetime.now().date()
            date_from_date = date_from_dt.date()
            
            if date_from_date < today:
                return request.make_json_response(self._error_response("date_from cannot be before today", 400))
            
            # Build domain for class schedule search
            domain = []
            domain.append(('start_datetime', '>=', date_from_dt))
            
            # Optional filters
            if kw.get('branch_id'):
                try:
                    domain.append(('company_id', '=', int(kw['branch_id'])))
                except ValueError:
                    return request.make_json_response(self._error_response("Invalid branch_id", 400))
            
            if kw.get('instructor_id'):
                try:
                    domain.append(('instructor_id', '=', int(kw['instructor_id'])))
                except ValueError:
                    return request.make_json_response(self._error_response("Invalid instructor_id", 400))
            
            if kw.get('class_name'):
                domain.append(('class_id.name', 'ilike', kw['class_name']))
            
            if kw.get('studio_name'):
                domain.append(('studio_id.name', 'ilike', kw['studio_name']))
            
            if kw.get('state'):
                domain.append(('state', '=', kw['state']))
            
            if kw.get('is_free') is not None:
                domain.append(('is_free', '=', kw['is_free'] == 'true'))
            
            if kw.get('booking_required') is not None:
                domain.append(('booking_required', '=', kw['booking_required'] == 'true'))
            
            if kw.get('time_from'):
                try:
                    time_from = datetime.strptime(kw['time_from'], '%H:%M:%S').time()
                    domain.append(('start_datetime', '>=', datetime.combine(date_from_dt, time_from)))
                except ValueError:
                    return request.make_json_response(self._error_response("Invalid time_from format. Use HH:MM:SS", 400))
            
            if kw.get('difficulty_level') and kw['difficulty_level'] != 'all_levels':
                # Note: difficulty_level is not currently stored in the model
                # This can be enhanced when the field is added
                pass
            
            if kw.get('class_category'):
                domain.append(('class_id.name', 'ilike', kw['class_category']))
            
            # Pagination
            limit = min(int(kw.get('limit', 50)), 100)  # Max 100 records
            offset = max(int(kw.get('offset', 0)), 0)  # Min 0
            
            # Sorting
            sort_by = kw.get('sort_by', 'start_datetime')
            sort_order = kw.get('sort_order', 'asc')
            
            # Validate sort fields
            allowed_sort_fields = ['start_datetime', 'class_name', 'instructor_name', 'studio_name']
            if sort_by not in allowed_sort_fields:
                sort_by = 'start_datetime'
            
            # Search for class schedules
            class_schedules = request.env['class.schedule'].sudo().search(
                domain, 
                limit=limit, 
                offset=offset,
                order=f"{sort_by} {sort_order}"
            )
            
            # Format response
            fitness_classes = [self._format_fitness_class(cs) for cs in class_schedules]
            
            # Get total count for pagination
            total_count = request.env['class.schedule'].sudo().search_count(domain)
            
            return request.make_json_response({
                'success': True,
                'fitness_classes': fitness_classes,
                'pagination': {
                    'total_count': total_count,
                    'limit': limit,
                    'offset': offset,
                    'has_more': (offset + limit) < total_count
                }
            })
            
        except Exception as e:
            _logger.error(f"Failed to get fitness classes: {str(e)}")
            return request.make_json_response(self._error_response(f"Internal server error: {str(e)}", 500))

    @http.route('/amore/api/fitness-classes/book', type='json', auth='none', methods=['POST'], csrf=False)
    def book_fitness_class(self, **post):
        """
        Book a fitness class for a member.
        Requires membership_id in the JSON body.
        """
        try:
            # Get body parameters - use post parameter for JSON requests
            params = json.loads(request.httprequest.data)
            if not params:
                return self._error_response("No data provided in request body")
            
            # Validate required fields
            class_id = params.get('class_id')
            membership_id = params.get('membership_id')
            
            if not class_id:
                return self._error_response("class_id is required")
            
            if not membership_id:
                return self._error_response("membership_id is required")

            # Get member
            partner = self._get_partner_by_membership(membership_id)
            
            # Get class schedule
            class_schedule = request.env['class.schedule'].sudo().browse(int(class_id))
            if not class_schedule.exists():
                return self._error_response("Class not found", 404)
            
            # Check if class is available for booking
            if class_schedule.state not in ['new', 'registration']:
                return self._error_response("Class is not available for booking", 400)


            # Check if member has valid fitness package.
            # Pass class_period_type flag from class schedule so that:
            # - peak-period classes require a peak-enabled package
            # - non-peak classes accept any fitness package
            if not partner.has_valid_gym_package(
                booking_date=_get_booking_date_for_package_validation(class_schedule.start_datetime),
                peak_periods=(class_schedule.class_period_type == 'normal'),
                company_id=class_schedule.company_id.id,
            ):
                booking_date = _get_booking_date_for_package_validation(class_schedule.start_datetime)
                suspension_message = partner._get_fitness_suspension_booking_block_message(booking_date)
                if suspension_message:
                    return self._error_response(suspension_message, 400)
                return self._error_response("No valid fitness package found", 400)
            
            # Check if member already has a booking for this class
            existing_booking = request.env['class.booking'].sudo().search([
                ('partner_id', '=', partner.id),
                ('class_schedule_id', '=', class_schedule.id),
                ('state', 'not in', ['cancelled', 'trainer_cancelled', 'forfeited'])
            ], limit=1)
            
            if existing_booking:
                return self._error_response("Member already has a booking for this class", 400)
            
            # Determine booking state for mobile app:
            # - Respect Booking Limit for mobile app bookings: once reached, new mobile bookings go to waiting list.
            # - Respect Class Limit via available: when no more physical slots, also go to waiting list.
            # Odoo back-office bookings are only constrained by Class Limit (handled in regular UI logic).
            is_over_booking_limit = class_schedule._is_overbooking_limit()
            is_waiting_list = is_over_booking_limit or class_schedule.available <= 0

            # Create booking
            booking_vals = {
                'partner_id': partner.id,
                'class_schedule_id': class_schedule.id,
                'company_id': class_schedule.company_id.id,
                'state': 'waiting_list' if is_waiting_list else 'booked',
                'from_mobile_app': True,
            }

            booking = request.env['class.booking'].sudo().with_user(request.env.ref('am_mobile_api.user_mobile_bot')).create(booking_vals)
            return {
                'success': True,
                'booking': self._format_class_booking(booking),
                'message': 'Fitness class booked successfully'
            }
            
        except ValidationError as e:
            return self._error_response(str(e), 400)
        except Exception as e:
            _logger.error(f"Failed to book fitness class: {str(e)}")
            return self._error_response(f"Booking failed: {str(e)}", 500)

    @http.route('/amore/api/fitness-classes/available-spots', type='json', auth='none', methods=['POST'], csrf=False)
    def get_available_spots(self, **post):
        """
        Get available spots for a fitness class.
        Requires class_id in the JSON body.
        """
        try:
            # Get body parameters - use post parameter for JSON requests
            params = json.loads(request.httprequest.data)
            if not params:
                return self._error_response("No data provided in request body")
            
            class_id = params.get('class_id')
            if not class_id:
                return self._error_response("class_id is required")
            
            # Get class schedule
            class_schedule = request.env['class.schedule'].sudo().browse(int(class_id))
            if not class_schedule.exists():
                return self._error_response("Class not found", 404)
            
            # Get studio spots
            studio = class_schedule.studio_id
            if not studio:
                return self._error_response("Class has no studio assigned", 400)
            
            total_spots = studio.spot_max or 0
            booked_spots = [b.spot for b in class_schedule.booking_ids_active_no_cancel.filtered(
                lambda b: b.spot or b.spot == 0
            )]

            blocked_spots = [b.number for b in studio.blocked_spot_ids]
            
            # Calculate available spots
            available_spots = [i for i in range(1, total_spots + 1) if i not in blocked_spots + booked_spots]
            
            return {
                'success': True,
                'studio_name': studio.name,
                'total_spots': total_spots,
                'class_limit': class_schedule.class_limit,
                'api_booking_limit': class_schedule.booking_limit,
                'booked_spots': booked_spots,
                'blocked_spots': blocked_spots,
                'available_spots': available_spots  # API expects available spots in this field
            }
            
        except Exception as e:
            _logger.error(f"Failed to get available spots: {str(e)}")
            return self._error_response(f"Failed to get available spots: {str(e)}", 500)

    @http.route('/amore/api/fitness-classes/select-spot', type='json', auth='none', methods=['POST'], csrf=False)
    def select_spot(self, **post):
        """
        Assign a specific spot to a class booking after booking is created.
        The spot must be available.
        """
        try:
            # Get body parameters - use post parameter for JSON requests
            params = json.loads(request.httprequest.data)
            if not params:
                return self._error_response("No data provided in request body")
            
            booking_id = params.get('booking_id')
            spot = params.get('spot')
            
            if not booking_id:
                return self._error_response("booking_id is required")
            
            if not spot:
                return self._error_response("spot is required")
            
            # Get booking
            booking = request.env['class.booking'].sudo().browse(int(booking_id))
            if not booking.exists():
                return self._error_response("Booking not found", 404)
            
            # Check if spot is available
            class_schedule = booking.class_schedule_id
            studio = class_schedule.studio_id
            
            if not studio:
                return self._error_response("Class has no studio assigned", 400)
            
            total_spots = studio.spot_max or 0
            if spot < 1 or spot > total_spots:
                return self._error_response(f"Invalid spot number. Must be between 1 and {total_spots}", 400)
            
            # Check if spot is already taken
            existing_booking = request.env['class.booking'].sudo().search([
                ('class_schedule_id', '=', class_schedule.id),
                ('spot', '=', spot),
                ('state', 'in', ['booked', 'show_up']),
                ('id', '!=', booking.id)
            ], limit=1)
            
            if existing_booking:
                return self._error_response("Spot is already taken", 400)
            
            # Assign spot to booking
            booking.write({'spot': spot})
            
            return {
                'success': True,
                'message': 'Spot selected successfully'
            }
            
        except Exception as e:
            _logger.error(f"Failed to select spot: {str(e)}")
            return self._error_response(f"Failed to select spot: {str(e)}", 500)

    @http.route('/amore/api/fitness-classes/cancel', type='json', auth='none', methods=['POST'], csrf=False)
    def cancel_fitness_booking(self, **post):
        """
        Cancel an existing fitness class booking.
        Requires membership_id in the JSON body.
        """
        try:
            # Get body parameters - use post parameter for JSON requests
            params = json.loads(request.httprequest.data)
            if not params:
                return self._error_response("No data provided in request body")
            
            booking_id = params.get('booking_id')
            if not booking_id:
                return self._error_response("booking_id is required")


            
            # Get booking
            booking = request.env['class.booking'].sudo().search([
                ('id', '=', int(booking_id)),
            ], limit=1)
            
            if not booking:
                return self._error_response("Booking not found", 404)
            
            # Check if booking can be cancelled
            if booking.state not in ['booked', 'waiting_list']:
                return self._error_response("Booking cannot be cancelled in current state", 400)
            
            # Check time window: mobile cancellations must be at least 5 hours
            # before class start time.
            now = fields.Datetime.now()
            if booking.class_start_datetime and booking.state == 'booked':
                # If the remaining time is less than 5 hours, block cancellation.
                if booking.class_start_datetime <= now:
                    return self._error_response("Cannot cancel booking for class that has already started", 400)
                if (booking.class_start_datetime - now).total_seconds() < 5 * 3600:
                    return self._error_response(
                        "You can only cancel a booking at least 5 hours before the class start time.",
                        400,
                    )

            # Cancel booking
            booking.write({'state': 'cancelled'})

            # Log cancellation in chatter and trigger waiting list promotion for mobile bookings
            try:
                cancel_time = fields.Datetime.now()
                msg = "Booking cancelled via mobile app at %s." % (
                    fields.Datetime.to_string(cancel_time),
                )
                booking.message_post(body=msg)
            except Exception:
                # Avoid breaking API on logging errors
                _logger.exception("Failed to log mobile cancellation for booking %s", booking.id)

            try:
                if booking.class_schedule_id:
                    booking.class_schedule_id.next_waiting_list(from_mobile_app=True)
            except Exception:
                _logger.exception(
                    "Failed to promote next waiting list booking after mobile cancellation for schedule %s",
                    booking.class_schedule_id.id if booking.class_schedule_id else False,
                )

            return {
                'success': True,
                'message': 'Booking cancelled successfully'
            }
            
        except ValidationError as e:
            return self._error_response(str(e), 400)
        except Exception as e:
            _logger.error(f"Failed to cancel fitness booking: {str(e)}")
            return self._error_response(f"Failed to cancel booking: {str(e)}", 500)

    @http.route('/amore/api/fitness-classes/waiting-list', type='http', auth='none', methods=['GET'], csrf=False)
    def get_waiting_list(self, **kw):
        """
        Get the waiting queue for a specific class schedule.
        Returns class bookings in 'waiting_list' state, ordered by queue position
        (first in queue = position 1). Reindexed so the API clearly shows who is first.

        Query parameters:
            class_schedule_id: Required. The class schedule ID.

        Response:
            success, class_schedule_id, class_info (name, start_datetime), waiting_list [{ position, booking_id, membership_id, member_name, joined_at, waiting_no }]
        """
        try:
            class_schedule_id = kw.get('class_schedule_id')
            if not class_schedule_id:
                return request.make_json_response(
                    self._error_response("class_schedule_id is required", 400)
                )
            try:
                schedule_id = int(class_schedule_id)
            except (TypeError, ValueError):
                return request.make_json_response(
                    self._error_response("class_schedule_id must be a valid integer", 400)
                )

            schedule = request.env['class.schedule'].sudo().browse(schedule_id)
            if not schedule.exists():
                return request.make_json_response(
                    self._error_response("Class schedule not found", 404)
                )

            # Get waiting list: same order as class.schedule booking_ids_waiting / _compute_index (create_date, id)
            waiting_bookings = request.env['class.booking'].sudo().search([
                ('class_schedule_id', '=', schedule_id),
                ('state', '=', 'waiting_list'),
            ], order='create_date ASC, id ASC')

            # Reindex: position 1 = first in queue
            waiting_list = [
                self._format_waiting_list_booking(booking, position)
                for position, booking in enumerate(waiting_bookings, start=1)
            ]

            return request.make_json_response({
                'success': True,
                'class_info': {
                    'class_name': schedule.class_id.name if schedule.class_id else '',
                    'start_datetime': schedule.start_datetime.strftime('%Y-%m-%dT%H:%M:%S') if schedule.start_datetime else None,
                    'end_datetime': schedule.end_datetime.strftime('%Y-%m-%dT%H:%M:%S') if schedule.end_datetime else None,
                },
                'waiting_list': waiting_list,
                'total': len(waiting_list),
            })
        except Exception as e:
            _logger.error(f"Failed to get waiting list: {str(e)}")
            return request.make_json_response(
                self._error_response(f"Failed to get waiting list: {str(e)}", 500)
            )

    @http.route('/amore/api/fitness-classes/class-type', type='http', auth='none', methods=['GET'], csrf=False)
    def get_class_type(self, **get):
        """
        Get all class types.
        Response:
        {
            "success": true,
            "class_types": {
                "1": "Yoga",
                "2": "Pilates"
            }
        }
        """
        class_types = request.env['fitness.class'].sudo().search([])
        return request.make_json_response({
            'success': True,
            'class_types': [{'id': class_type.id, 'name': class_type.name} for class_type in class_types]
        })
        
    @http.route('/amore/api/fitness-classes/studio', type='http', auth='none', methods=['GET'], csrf=False)
    def get_studio_list(self, **params):
        """
        Get all studios.
        Response:
        {
            "success": true,
            "studios": [
                {
                    "id": 1,
                    "name": "...",
                    "spot_max": int,
                    "branch_name": "...",
                    "branch_code": "..."
                }
            ]
        }
        """

        branch_code = params.get('branch_code')
        studio_id = params.get('studio_id')

        # Studio by ID (optional)
        if studio_id:
            studio = request.env['branch.studio'].sudo().search(
                [('id', '=', studio_id)], limit=1
            )
            if not studio:
                return request.make_json_response({
                    'success': False,
                    'error': 'studio_id not found'
                })

            return request.make_json_response({
                'success': True,
                'studios': [{
                    'id': studio.id,
                    'name': studio.name,
                    'total_spots': studio.spot_max,
                    'branch_name': studio.company_id.name,
                    'branch_code': studio.company_id.company_registry,
                }]
            })

        # branch_code is always required
        if not branch_code:
            return request.make_json_response({
                'success': False,
                'error': 'branch_code is required'
            })
        # Search company by branch_code
        company = request.env['res.company'].sudo().search(
            [('company_registry', '=', branch_code)],
            limit=1
        )
        if not company:
            return request.make_json_response({
                'success': False,
                'error': 'branch_code not found'
            })

        # Search studio list
        studios = request.env['branch.studio'].sudo().search([
            ('company_id', '=', company.id)
        ])

        return request.make_json_response({
            'success': True,
            'studios': [{
                'id': studio.id,
                'name': studio.name,
                'spot_max': studio.spot_max,
                'branch_name': studio.company_id.name,
                'branch_code': studio.company_id.company_registry,
            } for studio in studios]
        })
