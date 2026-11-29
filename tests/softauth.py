# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Yu-muimi
# passkey-vault-kit-V2 — https://github.com/Yu-muimi （ライセンスの全文は LICENSE）
"""試験の道具：ソフトウェアで模したパスキー（attestation: none, ES256）と、端末と同じ形の復旧コード"""
import base64
import hashlib
import json
import os

import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

ORIGIN = "http://localhost"


def b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


class SoftAuthenticator:
    """パスキーの代わり。uv=False で「本人確認なし」の答えを作れる"""

    def __init__(self):
        self.creds = {}

    def create(self, opts, origin=ORIGIN, uv=True, sk=False):
        key = ec.generate_private_key(ec.SECP256R1())
        n = key.public_key().public_numbers()
        cose = {1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")}
        cid = os.urandom(16)
        rp = opts["rp"]["id"]
        auth = hashlib.sha256(rp.encode()).digest() + bytes([0x41 | (0x04 if uv else 0)]) + (0).to_bytes(4, "big") \
            + bytes(16) + len(cid).to_bytes(2, "big") + cid + cbor2.dumps(cose)
        cd = json.dumps({"type": "webauthn.create", "challenge": opts["challenge"], "origin": origin}).encode()
        self.creds[cid] = [key, rp, unb64(opts["user"]["id"]), 0]
        return {"id": b64(cid), "rawId": b64(cid), "type": "public-key", "clientExtensionResults": {},
                "authenticatorAttachment": "cross-platform" if sk else "platform",
                "response": {"clientDataJSON": b64(cd), "transports": ["usb", "nfc"] if sk else ["internal"],
                             "attestationObject": b64(cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth}))}}

    def get(self, opts, origin=ORIGIN, cid=None, handle=None):
        allow = [unb64(c["id"]) for c in opts.get("allowCredentials") or []]
        cid = cid or next((c for c in self.creds if not allow or c in allow), None) or next(iter(self.creds))
        key, rp, h, count = self.creds[cid]
        count += 1
        self.creds[cid][3] = count
        auth = hashlib.sha256(rp.encode()).digest() + bytes([0x05]) + count.to_bytes(4, "big")
        cd = json.dumps({"type": "webauthn.get", "challenge": opts["challenge"], "origin": origin}).encode()
        sig = key.sign(auth + hashlib.sha256(cd).digest(), ec.ECDSA(hashes.SHA256()))
        return {"id": b64(cid), "rawId": b64(cid), "type": "public-key", "clientExtensionResults": {},
                "response": {"authenticatorData": b64(auth), "clientDataJSON": b64(cd), "signature": b64(sig),
                             "userHandle": b64(handle or h)}}


ALPHA = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def new_rcode():
    """端末（common.js の recovery.newCode）と同じ形の復旧コード"""
    raw = "".join(ALPHA[b % 32] for b in os.urandom(24))
    return "-".join(raw[i:i + 4] for i in range(0, 24, 4))


def rauth(code):
    """端末（common.js の recovery.auth）と同じ確認用の値：HKDF-SHA256(復旧コード, salt=pkvault2, info=recovery/auth)"""
    norm = "".join(ch for ch in code.upper() if ch.isalnum())
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=b"pkvault2", info=b"recovery/auth").derive(norm.encode()).hex()


def solve_pow(c):
    p = c.get("/api/auth/pow").get_json()
    n = 0
    while int.from_bytes(hashlib.sha256(f"{p['token']}:{n}".encode()).digest(), "big") >> (256 - p["bits"]) != 0:
        n += 1
    return {"pow_token": p["token"], "pow_nonce": str(n)}
