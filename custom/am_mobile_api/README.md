# Amore Mobile API Module

RESTful API for Amore Fitness Management System enabling mobile/web app integration.

## Features

- 🔐 **Secure API Key Authentication** with rate limiting
- 👥 **Member Management** - registration, profiles, updates  
- 📦 **Package System** - browse, purchase packages
- 🏃 **Booking Management** - fitness classes, personal training
- 🎁 **Loyalty System** - points balance, redemption
- 📊 **Analytics** - request logging, usage statistics

## Quick Start

1. Install the module in Odoo
2. Assign users to "API User" group
3. Generate API key in user preferences
4. Use Authorization header: `Authorization: Basic your-api-key`

## API Endpoints

- `POST /amore/api/members` - Register member
- `GET /amore/api/packages` - Get packages
- `GET /amore/api/members/{id}/bookings` - Get booking history
- `POST /amore/api/members/{id}/profile` - Update profile
- `GET /amore/api/members/{id}/loyalty` - Get loyalty points

## Example Usage

```bash
curl -X POST "http://your-domain/amore/api/members" \
  -H "Authorization: Basic your-api-key-here" \
  -H "Content-Type: application/json" \
  -d '{"name": "John Doe", "email": "john@example.com", "mobile": "+65 9876 5432"}'
```

## Documentation

See `amore_api_documentation.yaml` for complete OpenAPI specification.

## License

LGPL-3 