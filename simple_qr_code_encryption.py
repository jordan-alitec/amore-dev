import base64
import hashlib
import os
import struct
from datetime import datetime

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import qrcode

# Compact v3 binary format:
# token = "v3." + urlsafe_b64_no_pad(nonce(12) + AESGCM(ciphertext+tag))
# plaintext payload layout:
# [1 byte prefix_code][4 bytes member_number][4 bytes unix_ts]
# [4 bytes lon_scaled][4 bytes lat_scaled]

PREFIX_TO_CODE = {"NMC": 1, "BJ": 2}
CODE_TO_PREFIX = {v: k for k, v in PREFIX_TO_CODE.items()}


def derive_aes_key(branch_code):
    return hashlib.sha256(branch_code.encode()).digest()


def b64url_nopad(raw_bytes):
    return base64.urlsafe_b64encode(raw_bytes).decode().rstrip("=")


def b64url_decode_nopad(raw_str):
    padded = raw_str + ("=" * ((4 - len(raw_str) % 4) % 4))
    return base64.urlsafe_b64decode(padded.encode())


def split_member_id(member_id):
    raw = str(member_id).strip().upper()
    for prefix in PREFIX_TO_CODE:
        if raw.startswith(prefix):
            return PREFIX_TO_CODE[prefix], int(raw[len(prefix):])
    raise ValueError("Unsupported member prefix")


def join_member_id(prefix_code, numeric_part):
    prefix = CODE_TO_PREFIX.get(prefix_code)
    if not prefix:
        raise ValueError("Unsupported prefix code")
    return f"{prefix}{numeric_part}"


def encrypt_v3(payload_dict, branch_code):
    aesgcm = AESGCM(derive_aes_key(branch_code))
    nonce = os.urandom(12)
    prefix_code, member_num = split_member_id(payload_dict["member_id"])
    ts = int(datetime.strptime(payload_dict["time_generated"], "%Y-%m-%d %H:%M:%S").timestamp())
    lon_scaled = int(round(float(payload_dict["longitude"]) * 100000))
    lat_scaled = int(round(float(payload_dict["latitude"]) * 100000))
    raw = struct.pack(">BIIII", prefix_code, member_num, ts, lon_scaled, lat_scaled)
    encrypted = aesgcm.encrypt(nonce, raw, b"kiosk-qr-v3")
    return "v3." + b64url_nopad(nonce + encrypted)


def decrypt_v3(token, branch_code):
    if not token.startswith("v3."):
        raise ValueError("Invalid v3 token prefix")
    aesgcm = AESGCM(derive_aes_key(branch_code))
    blob = b64url_decode_nopad(token[3:])
    nonce, ciphertext = blob[:12], blob[12:]
    raw = aesgcm.decrypt(nonce, ciphertext, b"kiosk-qr-v3")
    if len(raw) != 17:
        raise ValueError("Invalid v3 payload length")
    prefix_code, member_num, ts, lon_scaled, lat_scaled = struct.unpack(">BIIII", raw)
    return {
        "member_id": join_member_id(prefix_code, member_num),
        "time_generated": datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S"),
        "longitude": str(lon_scaled / 100000.0),
        "latitude": str(lat_scaled / 100000.0),
    }


if __name__ == "__main__":
    data = {
        "member_id": "NMC107795",
        "time_generated": "2025-01-13 19:15:47",
        "longitude": "103.739810",
        "latitude": "1.334743",
    }

    branch_code = "AM"
    encrypted_token = encrypt_v3(data, branch_code)
    recovered_data = decrypt_v3(encrypted_token, branch_code)

    print(f"\nEncrypted v3 token: {encrypted_token}")
    print(f"Token length: {len(encrypted_token)}")
    print(f"Decrypted JSON: {recovered_data}\n")

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    qr.add_data(encrypted_token)
    qr.make(fit=True)
    img = qr.make_image(fill="black", back_color="white")
    img.save("encrypted_qr.png")
    print("QR code saved as 'encrypted_qr.png'")
