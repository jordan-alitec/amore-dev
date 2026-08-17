#!/usr/bin/env python3
"""
Test helper for mobile QR token API.

How to use:
1) Edit the CONFIG block below.
2) Run:
   python3 test_script.py
"""

import json
import sys
from datetime import datetime
from urllib.parse import urlparse

import requests

try:
    import qrcode
except Exception:
    qrcode = None

# ---------------------------------------------------------------------------
# CONFIG: edit these values directly, then run `python3 test_script.py`
# ---------------------------------------------------------------------------
CONFIG = {
    "host": "http://localhost:8049",
    "api_key": "123456",
    "membership_id": "BJ10000000",
    "longitude": 103.73981,
    "latitude": 1.334743,
    "branch_code": "BJ",
    "endpoint": "/amore/api/qr/generate",
    "timeout": 20,
    "insecure": False,
    "output": f"mobile_qr.png",
}


def build_url(host, endpoint):
    return host.rstrip("/") + "/" + endpoint.lstrip("/")


def unwrap_odoo_response(raw_json):
    """
    Supports either:
    - plain dict: {"success": true, "token": "..."}
    - jsonrpc-like dict: {"jsonrpc":"2.0", "id":..., "result": {...}}
    """
    if isinstance(raw_json, dict) and isinstance(raw_json.get("result"), dict):
        return raw_json["result"]
    return raw_json


def generate_qr_png(token, output_path):
    if qrcode is None:
        raise RuntimeError(
            "qrcode library is not installed. Install with: pip install qrcode[pil]"
        )
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    qr.add_data(token)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    img.save(output_path)


def main():
    required_keys = ["host", "api_key", "membership_id"]
    missing = [key for key in required_keys if not CONFIG.get(key) or "PUT_YOUR" in str(CONFIG.get(key))]
    if missing:
        print(
            "Please edit CONFIG first. Missing/placeholder keys: %s" % ", ".join(missing),
            file=sys.stderr,
        )
        return 1

    host = CONFIG["host"]
    parsed = urlparse(host)
    if parsed.scheme == "https" and (parsed.hostname in ("localhost", "127.0.0.1")):
        print(
            "Config warning: HTTPS on localhost usually fails for plain Odoo ports.\n"
            "Use 'http://localhost:<port>' for local Docker Odoo, or use your ngrok HTTPS URL.",
            file=sys.stderr,
        )
    url = build_url(host, CONFIG.get("endpoint", "/api/qr/generate"))
    payload = {
        "membership_id": CONFIG["membership_id"],
        "longitude": CONFIG.get("longitude"),
        "latitude": CONFIG.get("latitude"),
        "branch_code": CONFIG.get("branch_code"),
    }
    headers = {
        "Authorization": f"Basic {CONFIG['api_key']}",
        "Content-Type": "application/json",
    }

    print(f"POST {url}")
    print(f"Payload: {json.dumps(payload)}")

    try:
        resp = requests.post(
            url,
            data=json.dumps(payload),
            headers=headers,
            timeout=int(CONFIG.get("timeout", 20)),
            verify=not bool(CONFIG.get("insecure", False)),
        )
    except Exception as exc:
        print(f"Request failed: {exc}", file=sys.stderr)
        if "WRONG_VERSION_NUMBER" in str(exc) or "SSL" in str(exc):
            print(
                "Hint: This looks like HTTPS-to-HTTP mismatch. "
                "Try host='http://localhost:8049' (or your HTTPS ngrok URL).",
                file=sys.stderr,
            )
        return 1

    print(f"HTTP {resp.status_code}")
    try:
        raw = resp.json()
    except Exception:
        print("Response is not JSON:", file=sys.stderr)
        print(resp.text, file=sys.stderr)
        return 1

    data = unwrap_odoo_response(raw)
    print("Response:", json.dumps(data, indent=2))

    if not isinstance(data, dict) or not data.get("success"):
        print("API did not return success=true", file=sys.stderr)
        return 1

    token = data.get("token")
    if not token:
        print("API success response has no token", file=sys.stderr)
        return 1

    try:
        generate_qr_png(token, CONFIG.get("output") or "mobile_qr.png")
    except Exception as exc:
        print(f"Failed to generate QR image: {exc}", file=sys.stderr)
        return 1

    print(f"Token: {token}")
    print(f"QR image saved: {CONFIG.get('output')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
