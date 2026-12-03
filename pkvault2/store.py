# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Yu-muimi
# passkey-vault-kit-V2 — https://github.com/Yu-muimi （ライセンスの全文は LICENSE）
"""DB・サーバー秘密鍵・初期設定コード（developed by Yu-muimi — https://github.com/Yu-muimi）

初期設定コードはサーバーに平文で残さない（サーバー秘密鍵で作った HMAC だけを DB に置く）。
平文は data/setup-code.txt（権限 600。サーバーに入れる人だけが読める）に書き、最初の管理者が登録したら消す。
"""
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time
from datetime import datetime
from pathlib import Path

SETUP_FILE = "setup-code.txt"
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # 見間違えやすい 0 O 1 I を除いた32文字

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT, -- 消した人の番号は使い回さない（アプリの表が番号で持つデータを、次の人に見せないため）
  handle TEXT NOT NULL UNIQUE,          -- パスキーに入れる利用者の識別子（ランダム32バイト。名前とは無関係）
  name TEXT NOT NULL,                   -- ユーザー名（自由。重なってよい）
  uid_hash TEXT UNIQUE,                 -- ユーザーID（英数字12文字・重ならない）の照合用 HMAC
  uid_enc TEXT,                         -- ユーザーID（表示用。サーバー秘密鍵で暗号化）
  recovery_hash TEXT,                   -- 復旧キーの確認用の値の HMAC（復旧キーそのものはサーバーに届かない）
  recovery_salt TEXT,
  recovery_created TEXT,
  session_days INTEGER NOT NULL DEFAULT 1,   -- ログインを保つ期間（0＝毎回・1・7・30）
  delete_after TEXT,                    -- 退会の手続き中：この日時を過ぎたら完全に削除（それまでにログインすれば取り消し）
  is_admin INTEGER NOT NULL DEFAULT 0,  -- 初期設定コードで登録した1人だけ
  banned INTEGER NOT NULL DEFAULT 0,    -- 利用停止（管理者が決める）
  created TEXT NOT NULL,
  last_login TEXT
);
CREATE TABLE IF NOT EXISTS passkeys(
  id TEXT PRIMARY KEY,                  -- パスキーの ID（base64url）
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  public_key BLOB NOT NULL,
  sign_count INTEGER NOT NULL DEFAULT 0,
  transports TEXT NOT NULL DEFAULT '',
  name TEXT NOT NULL DEFAULT '',
  aaguid TEXT NOT NULL DEFAULT '',
  kind TEXT NOT NULL DEFAULT '',        -- 'security-key'＝物理のセキュリティキー（2本そろって使える）
  pending INTEGER NOT NULL DEFAULT 0,   -- 1＝保留（セキュリティキーの1本目。2本目を登録するまでログインに使えない）
  rp_id TEXT NOT NULL,
  backed_up INTEGER NOT NULL DEFAULT 0,
  created TEXT NOT NULL,
  last_used TEXT
);
CREATE INDEX IF NOT EXISTS passkeys_user ON passkeys(user_id);
-- 端末ごとのログイン（割符）。id は端末の鍵の SHA-256（鍵そのものはサーバーに残さない）
CREATE TABLE IF NOT EXISTS sessions(
  id TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  passkey_id TEXT NOT NULL,             -- 復旧モードのときは ''
  scope TEXT NOT NULL DEFAULT 'full',   -- full＝ふつうのログイン / recovery＝新しいパスキーの登録だけ（15分）
  created INTEGER NOT NULL,
  last_seen INTEGER NOT NULL,
  ua TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS used_challenges(token TEXT PRIMARY KEY, at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS auth_log(
  id INTEGER PRIMARY KEY,
  at INTEGER NOT NULL,
  event TEXT NOT NULL,
  user_id INTEGER,
  net TEXT NOT NULL DEFAULT '',
  ua TEXT NOT NULL DEFAULT ''           -- ブラウザーの名乗り（200文字まで。本人の記録に端末の名前を出すため）
);
CREATE INDEX IF NOT EXISTS auth_log_event ON auth_log(event, at);
CREATE INDEX IF NOT EXISTS auth_log_user ON auth_log(user_id, at);
"""


def epoch():
    return int(time.time())


def now_text():
    return datetime.now().isoformat(timespec="seconds")


def connect(path, timeout=10):
    conn = sqlite3.connect(path, timeout=timeout)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA secure_delete=ON")
    return conn


def load_secret(data_dir: Path) -> str:
    """サーバー秘密鍵（data/secret.key）。なければ作る。複数のワーカーが同時に起動しても作れるのは1つだけ（O_EXCL）"""
    path = Path(data_dir) / "secret.key"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    for _ in range(50):
        key = path.read_text().strip()
        if len(key) == 64:
            return key
        time.sleep(0.05)
    raise RuntimeError("secret.key を読めませんでした")


def setup_hash(secret: str, code) -> str:
    norm = re.sub(r"[^A-Z0-9]", "", code.upper()) if isinstance(code, str) else ""
    return hmac.new(secret.encode(), b"pkvault2-setup:" + norm.encode(), hashlib.sha256).hexdigest()


LOG_KEEP_DAYS = 400  # 認証ログを残す日数


def purge(conn, session_max_days=90):
    """古いものの掃除（起動時と1時間ごと）：使ったチャレンジ（1日）・古い割符・認証ログ（400日）・退会の期限が過ぎた人"""
    conn.execute("DELETE FROM used_challenges WHERE at<?", (epoch() - 86400,))
    conn.execute("DELETE FROM sessions WHERE last_seen<?", (epoch() - session_max_days * 86400,))
    conn.execute("DELETE FROM auth_log WHERE at<?", (epoch() - LOG_KEEP_DAYS * 86400,))
    purge_withdrawn(conn)


def purge_withdrawn(conn):
    """退会の手続きから決まった日数が過ぎた人を、完全に消す（パスキー・割符もいっしょに消える）"""
    n = conn.execute("DELETE FROM users WHERE delete_after IS NOT NULL AND delete_after<?", (now_text(),)).rowcount
    if n:
        conn.execute("INSERT INTO auth_log(at,event,net) VALUES(?,?,?)", (epoch(), f"purge:{n}", ""))
    return n


def remove_setup_file(data_dir):
    try:
        os.remove(Path(data_dir) / SETUP_FILE)
    except FileNotFoundError:
        pass


def migrate(conn):
    """前の版の DB に、あとから足した欄を足す（足すだけ。消したり変えたりはしない）"""
    have = {r[1] for r in conn.execute("PRAGMA table_info(auth_log)")}
    if have and "ua" not in have:
        conn.execute("ALTER TABLE auth_log ADD COLUMN ua TEXT NOT NULL DEFAULT ''")


def init_db(path: Path, data_dir: Path, secret: str, session_days: int = 90):
    """起動時：表を作る。管理者がまだいなければ初期設定コードを作り、data/setup-code.txt に書く"""
    conn = connect(path)
    try:
        migrate(conn)
        conn.executescript(SCHEMA)
        conn.execute("PRAGMA journal_mode=WAL")
        setup_file = Path(data_dir) / SETUP_FILE
        # サーバー秘密鍵が前の起動と同じか（鍵そのものは残さず、鍵で作った確かめの値だけを置く）。
        # 入れ替わっていたら認証ログに残し（勝手に入れ替えられても気づけるように）、初期設定の前なら初期設定コードも作り直す
        key_check = hmac.new(secret.encode(), b"pkvault2-key-check", hashlib.sha256).hexdigest()
        row = conn.execute("SELECT value FROM settings WHERE key='key_check'").fetchone()
        key_changed = bool(row) and not hmac.compare_digest(row[0], key_check)
        if key_changed:
            conn.execute("INSERT INTO auth_log(at,event,net) VALUES(?,?,?)", (epoch(), "secret:changed", ""))
        conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('key_check',?)", (key_check,))
        if conn.execute("SELECT 1 FROM users WHERE is_admin=1 LIMIT 1").fetchone():
            conn.execute("DELETE FROM settings WHERE key='setup_code'")
            remove_setup_file(data_dir)
        elif (key_changed or not setup_file.exists()
              or not conn.execute("SELECT 1 FROM settings WHERE key='setup_code'").fetchone()):
            # ファイルを消したとき・秘密鍵が入れ替わったときは作り直す（前のコードは使えなくなる）
            code = "-".join("".join(secrets.choice(ALPHABET) for _ in range(4)) for _ in range(3))
            conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('setup_code',?)", (setup_hash(secret, code),))
            fd = os.open(setup_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(code + "\n")
            os.chmod(setup_file, 0o600)
        purge(conn, session_days)
        conn.commit()
    finally:
        conn.close()
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
