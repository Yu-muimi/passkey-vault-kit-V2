# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Yu-muimi
# passkey-vault-kit-V2 — https://github.com/Yu-muimi （ライセンスの全文は LICENSE）
"""pkvault2 — パスキーだけでログインする、アカウントと管理者つきの入り口（Flask に組み込む最小の部品）

developed by Yu-muimi (https://github.com/Yu-muimi)

    from flask import Flask
    from pkvault2 import PasskeyKit, Config

    app = Flask(__name__)
    kit = PasskeyKit(app, Config(app_name="My App"))

    @app.get("/api/hello")
    @kit.login_required
    def hello():
        return {"name": kit.current_user()["name"]}

組み込むと：
  - /api/auth/...・/api/passkeys...・/api/admin/... の API が増える（auth.py）
  - /login（ログイン画面）・/admin（管理画面。管理者だけ）と、画面の部品 /css /js /vendor /icons を配る（pkvault2/web）
  - ログインしていない要求は、API なら 401、画面ならログイン画面へ（Config.open_paths に書いた場所を除く）
  - 書き換える要求は、このアプリの画面からだけ受け付ける（ほかのサイトからの送信を断る）
  - 管理者がまだいなければ、data/setup-code.txt に初期設定コードを書く。これで登録した人が管理者になる
"""
import hashlib
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

from flask import abort, jsonify, redirect, request, send_from_directory
from flask.sessions import SecureCookieSessionInterface

from . import auth, store
from .config import Config

__all__ = ["PasskeyKit", "Config"]
__version__ = "2.0.0"

WEB = Path(__file__).resolve().parent / "web"
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; "
       "connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; "
       "object-src 'none'")


class KitSession(SecureCookieSessionInterface):
    """クッキーが消える日時を、本人が選んだ「ログインを保つ期間」（ttl）にする。
    「毎回」（ttl=0）は permanent にしないので、ブラウザーを閉じると消えるクッキーになる。
    クッキーの改ざん防止の署名は HMAC-SHA256（Flask の標準の SHA-1 から上げる）。中身は暗号化しない（署名だけ）"""

    digest_method = staticmethod(hashlib.sha256)
    salt = "pkvault2-cookie-session"

    def get_expiration_time(self, app, session):
        days = session.get("ttl")
        if session.permanent and isinstance(days, int) and days >= 1:
            return datetime.now(timezone.utc) + timedelta(days=days)
        return super().get_expiration_time(app, session)


class PasskeyKit:
    def __init__(self, app=None, config=None, **kw):
        self.config = config or Config(**kw)
        self.db_path = self.data_dir = None
        if app is not None:
            self.init_app(app)

    def init_app(self, app):
        c = self.config
        self.data_dir = Path(c.data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        try:  # data フォルダーは持ち主だけが開ける（700）。DB の作業用のファイル（-wal・-shm）もこれで守られる（Windows では効かない）
            os.chmod(self.data_dir, 0o700)
        except OSError:
            pass
        self.db_path = self.data_dir / c.db_name
        if not app.secret_key:
            app.secret_key = store.load_secret(self.data_dir)
        app.config.update(
            SESSION_COOKIE_NAME="pkv_session",
            SESSION_COOKIE_HTTPONLY=True,
            SESSION_COOKIE_SAMESITE="Lax",
            SESSION_COOKIE_SECURE=bool(c.rp_id),  # 本番（ドメインを決めたとき）は https でだけクッキーを送る
            PERMANENT_SESSION_LIFETIME=timedelta(days=max(c.session_choices)),
            SESSION_REFRESH_EACH_REQUEST=False,
        )
        if c.session_default not in c.session_choices:
            raise ValueError("session_default は session_choices の中から選んでください")
        app.session_interface = KitSession()
        if not app.config.get("MAX_CONTENT_LENGTH"):   # Flask は初めから None を入れているので、setdefault では効かない
            app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024
        app.json.ensure_ascii = False
        app.extensions[auth.EXT] = self
        app.teardown_appcontext(auth.close_db)
        # 順番に意味がある：名前の確認 → 送信元の確認 → 掃除 → ログインの確認
        app.before_request(self._known_host_only)
        app.before_request(self._same_origin_writes)
        app.before_request(self._purge)
        app.before_request(self._need_auth)
        app.after_request(self._headers)
        app.register_blueprint(auth.bp)
        app.add_url_rule("/login", "pkv_login", lambda: self.page("login.html"))
        app.add_url_rule("/admin", "pkv_admin", self._admin_page)
        for prefix in ("css", "js", "vendor", "icons"):
            app.add_url_rule(f"/{prefix}/<path:name>", f"pkv_{prefix}",
                             lambda name, prefix=prefix: send_from_directory(WEB / prefix, name))
        app.add_url_rule("/manifest.webmanifest", "pkv_manifest",
                         lambda: send_from_directory(WEB, "manifest.webmanifest", mimetype="application/manifest+json"))
        app.add_url_rule("/favicon.ico", "pkv_favicon", lambda: send_from_directory(WEB / "icons", "favicon-32.png"))
        store.init_db(self.db_path, self.data_dir, app.secret_key, c.session_max_days)

    # ---- 画面
    @staticmethod
    def page(name):
        """pkvault2/web の画面を返す（ログイン後の画面 index.html も、アプリからこれで返せる）"""
        return send_from_directory(WEB, name, max_age=0)

    def _admin_page(self):
        u = auth.current_user()
        if not u or not u["admin"]:
            abort(404)  # 管理者でなければ、ない場所と同じ（管理画面があることも見せない）
        return self.page("admin.html")

    # ---- 要求ごとの確認
    def _known_host_only(self):
        if not auth.allowed_host():
            abort(404)

    def _same_origin_writes(self):
        """書き換える要求は、このアプリの画面からだけ受け付ける"""
        if request.method in auth.SAFE:
            return None
        site = request.headers.get("Sec-Fetch-Site")
        if site and site not in ("same-origin", "none"):
            return jsonify(error="forbidden"), 403
        origin = request.headers.get("Origin")
        if origin and origin.split("://", 1)[-1].lower() != (request.host or "").lower():
            return jsonify(error="forbidden"), 403
        if request.path.startswith("/api/") and request.content_length and not request.is_json:
            return jsonify(error="JSON で送ってください"), 415
        return None

    _last_purge = 0.0

    def _purge(self):
        """1時間に1回：古いチャレンジ・割符・認証ログ（400日）と、退会の手続きから日数が過ぎた人を消す"""
        now = time.time()
        if now - self._last_purge < 3600:
            return None
        self._last_purge = now
        conn = store.connect(self.db_path)
        try:
            store.purge(conn, self.config.session_max_days)
            conn.commit()
        finally:
            conn.close()
        return None

    def _need_auth(self):
        c, path = self.config, request.path
        if path in c.open_paths or path.startswith(c.open_prefixes) or path.startswith("/api/auth/"):
            return None
        if path.startswith(("/api/passkeys", "/api/admin/", "/api/account", "/api/recovery/")):
            return None  # 部品の API は、それぞれの印（guard）で確かめる
        if auth.logged_in():
            auth.touch()
            return None
        if path.startswith("/api/") or request.method not in auth.SAFE:
            return jsonify(error="login"), 401
        nxt = request.full_path if request.query_string else path
        return redirect("/login?next=" + quote(nxt, safe="/?=&#"))

    def _headers(self, resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        resp.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if "text/html" in ctype:
            resp.headers.setdefault("Content-Security-Policy", CSP)
            resp.headers["Cache-Control"] = "no-store"  # ログアウト後に「戻る」で中身が出ないように
        elif request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    # ---- アプリから使う道具
    login_required = staticmethod(auth.guard())
    admin_required = staticmethod(auth.guard(admin=True))
    recent_auth_required = staticmethod(auth.guard(recent=True))

    @staticmethod
    def current_user():
        """ログイン中の人 {id, name, admin}。ログインしていなければ None"""
        return auth.current_user()

    @staticmethod
    def db():
        """この要求の DB の接続（アプリの表を同じ DB に置くとき）"""
        return auth.db()

    def connect(self):
        """要求の外（管理の道具など）で DB を開く"""
        return store.connect(self.db_path)
