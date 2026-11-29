# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Yu-muimi
# passkey-vault-kit-V2 — https://github.com/Yu-muimi （ライセンスの全文は LICENSE）
"""ユーザーID・復旧コードの照合・作業証明

developed by Yu-muimi (https://github.com/Yu-muimi)

- ユーザーID：英数字12文字（32種×12＝60ビット）。重ならないものを付ける。照合はサーバー秘密鍵つき HMAC、表示用は暗号化して持つ
- 復旧コード：端末で作る24文字（120ビット）。サーバーに届くのは、そこから端末で作った「確認用の値」だけ。
  サーバーはそれを HMAC(サーバー秘密鍵から作った鍵, ユーザーごとのソルト＋値) にして保存する
- 作業証明：復旧の総当たりを重くする（正しい人は1回だけなので負担は小さい）
"""
import base64
import hashlib
import hmac
import re
import secrets
import sqlite3

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from flask import current_app

from .store import epoch

ID_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # 0/O・1/I など紛らわしい字を除いた32文字
UID_LEN = 12
AUTH_RE = re.compile(r"^[0-9a-f]{64}$")           # 復旧コードから端末で作った確認用の値


def subkey(label):
    """サーバー秘密鍵から、用途ごとの鍵を作る"""
    k = current_app.secret_key
    return hmac.new(k.encode() if isinstance(k, str) else k, label.encode(), hashlib.sha256).digest()


def norm_code(s):
    return re.sub(r"[^A-Z0-9]", "", s.upper()) if isinstance(s, str) else ""


def fmt_code(code):
    c = norm_code(code)
    return "-".join(c[i:i + 4] for i in range(0, len(c), 4))


# ---------------------------------------------------------------- ユーザーID

def uid_lookup_hash(code):
    """照合用。検索に使うので決定的（ソルトなし）だが、サーバー秘密鍵つき HMAC なので DB だけが漏れても逆算できない"""
    return hmac.new(subkey("uid-lookup"), norm_code(code).encode(), hashlib.sha256).hexdigest()


def encrypt_uid(code):
    nonce = secrets.token_bytes(12)
    return base64.b64encode(nonce + AESGCM(subkey("uid-enc")).encrypt(nonce, norm_code(code).encode(), b"uid")).decode()


def decrypt_uid(enc):
    raw = base64.b64decode(enc)
    return fmt_code(AESGCM(subkey("uid-enc")).decrypt(raw[:12], raw[12:], b"uid").decode())


def assign_user_id(conn, uid):
    """重ならないランダムなユーザーIDを付け、表示の形（XXXX-XXXX-XXXX）で返す"""
    while True:
        code = "".join(secrets.choice(ID_ALPHABET) for _ in range(UID_LEN))
        h = uid_lookup_hash(code)
        if not conn.execute("SELECT 1 FROM users WHERE uid_hash=?", (h,)).fetchone():
            break
    conn.execute("UPDATE users SET uid_hash=?, uid_enc=? WHERE id=?", (h, encrypt_uid(code), uid))
    return fmt_code(code)


def user_code(row, conn=None):
    """表示用のユーザーID。サーバー秘密鍵（secret.key）を作り直したあとなどで読めないときは、
    conn があれば新しいユーザーIDを付け直し、使えなくなった復旧コード（前の鍵で作った照合の値）も消す。
    付け直したことは、アカウント画面の「復旧コードを作り直してください」で本人に伝わる"""
    if not row:
        return ""
    try:
        if row["uid_enc"]:
            return decrypt_uid(row["uid_enc"])
    except Exception:  # noqa: BLE001 — 前の鍵で暗号化したもの・壊れたもの
        pass
    if conn is None:
        return ""
    code = assign_user_id(conn, row["id"])
    conn.execute("UPDATE users SET recovery_hash=NULL, recovery_salt=NULL, recovery_created=NULL WHERE id=?", (row["id"],))
    conn.execute("INSERT INTO auth_log(at,event,user_id,net) VALUES(?,?,?,?)", (epoch(), "uid:reassign", row["id"], ""))
    return code


# ---------------------------------------------------------------- 復旧コード

def recovery_digest(salt, auth):
    return hmac.new(subkey("recovery"), f"{salt}:{auth}".encode(), hashlib.sha256).hexdigest()


def put_recovery(conn, uid, auth, now_text):
    """新しい復旧コード（の確認用の値）を預かる。前のコードは使えなくなる"""
    salt = secrets.token_hex(16)
    conn.execute("UPDATE users SET recovery_hash=?, recovery_salt=?, recovery_created=? WHERE id=?",
                 (recovery_digest(salt, auth), salt, now_text, uid))


def recovery_ok(row, auth):
    """確認用の値が合うか。ユーザーがいなくても同じだけ計算する（時間で見分けられないように）"""
    salt = row["recovery_salt"] if row and row["recovery_salt"] else "x"
    good = bool(AUTH_RE.match(auth or "")) and hmac.compare_digest(
        recovery_digest(salt, auth or ""), row["recovery_hash"] if row and row["recovery_hash"] else "0" * 64)
    return bool(row and row["recovery_salt"] and good)


# ---------------------------------------------------------------- 作業証明

def pow_sign(text):
    return hmac.new(subkey("pow"), text.encode(), hashlib.sha256).hexdigest()[:32]


def pow_token(bits):
    text = f"{secrets.token_hex(12)}.{epoch()}.{bits}"
    return f"{text}.{pow_sign(text)}"


def pow_ok(conn, token, nonce, min_bits, ttl=600):
    if not isinstance(token, str) or not isinstance(nonce, (str, int)) or isinstance(nonce, bool) or len(str(nonce)) > 40:
        return False
    try:
        rnd, ts, bits, sig = token.split(".")
        bits, ts = int(bits), int(ts)
    except ValueError:
        return False
    text = f"{rnd}.{ts}.{bits}"
    if not hmac.compare_digest(sig, pow_sign(text)) or epoch() - ts > ttl or bits < min_bits:
        return False
    if int.from_bytes(hashlib.sha256(f"{token}:{nonce}".encode()).digest(), "big") >> (256 - bits) != 0:
        return False
    try:  # 同じ証明の使い回しを防ぐ
        conn.execute("INSERT INTO used_challenges(token, at) VALUES(?,?)", ("pow:" + token, epoch()))
    except sqlite3.IntegrityError:
        return False
    return True
