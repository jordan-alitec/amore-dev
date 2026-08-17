# -*- coding: utf-8 -*-

import json
import logging
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta

from odoo import http, fields
from odoo.http import request
from odoo.exceptions import ValidationError, UserError, AccessError
from .general import AmoreApiController 

_logger = logging.getLogger(__name__)

class AmoreLoyaltyApiController(AmoreApiController):
    def _error_response(self, message, code=400):
        return {
            'success': False,
            'error': message,
            'code': code,
            'timestamp': datetime.now().timestamp()
        }

    @http.route('/amore/api/members/loyalty', type='http', auth='none', methods=['GET'], csrf=False)
    def get_member_loyalty(self, **kw):
        """
        Get all loyalty points information for a member.
        membership_id must be provided as a query parameter.
        """
        try:
            # Get membership ID from query params
            membership_id = kw.get('membership_id')
            if not membership_id:
                return request.make_json_response(self._error_response("membership_id is required"))
            
            # Get member
            partner = self._get_partner_by_membership(membership_id)
            
            # Get loyalty points (this would need to be implemented based on your loyalty system)
            # For now, returning mock data as per API documentation

            valid_loyalty = partner._get_valid_loyalty_point()
            if valid_loyalty:
                total_points = sum(valid_loyalty.mapped('balance'))  # This should come from actual loyalty system
                next_expiry_date = valid_loyalty[0].expiry_date  # This should be calculated from actual data
                next_expiring_amount =  valid_loyalty[0].balance  # This should be calculated from actual data
            else:
                total_points = 0
                next_expiry_date = None
                next_expiring_amount = 0
            
            return request.make_json_response({
                'success': True,
                'total_points': total_points,
                'next_expiry_date': next_expiry_date,
                'next_expiring_amount': next_expiring_amount
            })
            
        except ValidationError as e:
            return request.make_json_response(self._error_response(str(e), 404))
        except Exception as e:
            _logger.error(f"Failed to get member loyalty: {str(e)}")
            return request.make_json_response(self._error_response(f"Failed to get member loyalty: {str(e)}", 500))

    @http.route('/amore/api/members/loyalty/add', type='json', auth='none', methods=['POST'], csrf=False)
    def add_member_loyalty(self, **post):
        """
        Add loyalty points to a member's account.
        Amount must be positive. membership_id must be provided in the JSON body.
        """
        try:
            # Get body parameters - use post parameter for JSON requests
            params = json.loads(request.httprequest.data)
            if not params:
                return self._error_response("No data provided in request body")
            
            # Validate required fields
            amount = params.get('amount')
            membership_id = params.get('membership_id')
            
            if not amount:
                return self._error_response("amount is required")
            
            if not isinstance(amount, int) or amount <= 0:
                return self._error_response("amount must be a positive integer")
            
            if not membership_id:
                return self._error_response("membership_id is required")
            
            # Get member
            partner = self._get_partner_by_membership(membership_id)
            
            # Get optional fields
            note = params.get('note', '')
            expiry_date = params.get('expiry_date')
            
            # Parse expiry date if provided
            expiry_dt = None
            if expiry_date:
                try:
                    expiry_dt = datetime.strptime(expiry_date, '%Y-%m-%d').date()
                except ValueError:
                    return self._error_response("Invalid expiry_date format. Use YYYY-MM-DD")
            else:
                # Default to 1 year from now
                expiry_dt = fields.Date.today() + relativedelta(years=1)
            
            # Create actual loyalty record in amore.loyalty
            loyalty = request.env['amore.loyalty'].sudo().create({
                'partner_id': partner.id,
                'date': fields.Date.today(),
                'expiry_date': expiry_dt,
                'point': amount,
                'balance': amount,
                'note': note,
                'reset_point': False,
                'state': 'active',
            })

            # Recompute total points for this partner using existing loyalty logic
            partner.invalidate_cache(['loyalty_point'])
            total_points = partner.loyalty_point

            loyalty_record = {
                'id': loyalty.id,
                'point': loyalty.point,
                'balance': loyalty.balance,
                'date': loyalty.date.strftime('%Y-%m-%d') if loyalty.date else None,
                'expiry_date': loyalty.expiry_date.strftime('%Y-%m-%d') if loyalty.expiry_date else None,
                'state': loyalty.state,
            }
            
            return {
                'success': True,
                'loyalty_record': loyalty_record,
                'total_points': total_points,
                'message': 'Loyalty points added successfully'
            }
            
        except ValidationError as e:
            return self._error_response(str(e), 404)
        except Exception as e:
            _logger.error(f"Failed to add member loyalty: {str(e)}")
            return self._error_response(f"Failed to add loyalty points: {str(e)}", 500)