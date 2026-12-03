# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Yu-muimi
# passkey-vault-kit-V2 — https://github.com/Yu-muimi （ライセンスの全文は LICENSE）
"""ログインの窓口（パスキー・アカウント・ユーザーID・復旧キー・セッション・管理者）

developed by Yu-muimi (https://github.com/Yu-muimi)

- 最初の1人は「初期設定コード」（data/setup-code.txt）を持つ人だけが登録でき、その人が管理者になる。登録が済むとファイルと窓口は消える
- そのあとは、だれでもユーザー名（自由）を決めて新規登録できる。ユーザーID（英数字12文字・重ならない）は自動で付く
- 登録のとき、端末で復旧キーを作って本人に見せる（控えるかどうかは本人が決める）。パスキーをすべてなくしたら、ユーザーID＋復旧キーで
  「復旧モード」（15分・新しいパスキーの登録だけ）に入れる。登録が済むと復旧キーは作り直し、ほかの端末はログアウト
- ログインはパスキーだけ（名前の入力なし）。この端末か、スマホのパスキー（QR）
- ログインは「割符」方式：端末のクッキーには乱数の鍵だけ、サーバーの sessions 表にその指紋（SHA-256）と最後に使った時刻。
  ログインを保つ期間は本人が選ぶ（毎回・1日・7日・30日）。延ばすときはパスキーで確かめる。使えば、そこから延びる
- 物理のセキュリティキーは2本必須：1本目は「保留」にして、2本目を登録したら両方を使えるようにする（1本だけだと、なくしたら困るため）
- 退会：すぐにすべての端末をログアウトし、withdraw_days 日後に完全に削除。それまでにパスキーでログイン（か復旧）すれば取り消し
- パスキーの追加・削除、期間を延ばす、復旧キーの作り直し、端末のログアウト、退会、管理者の操作の前は、
  10分以内にパスキーで確かめていること

  GET  /api/auth/state                    ログイン中か・初期設定が要るか・新規登録できるか・復旧モードか
  POST /api/auth/setup/options|finish     初期設定コード → 最初の管理者
  POST /api/auth/register/options|finish  新規登録（ユーザー名 → パスキー）
  POST /api/auth/passkey/options|verify   ログイン（ログイン中なら本人確認）
  GET  /api/auth/pow                      復旧の作業証明の問題
  POST /api/auth/recover                  {user_id, auth, pow_token, pow_nonce} → 復旧モード
  POST /api/recovery/passkey/options|finish  復旧モードで新しいパスキーを登録（finish で新しい復旧キーも預ける）
  POST /api/auth/logout
  GET  /api/account                       自分（ユーザー名・ユーザーID・ログインを保つ期間）
  POST /api/account/name                  {name}  ユーザー名を変える
  POST /api/account/session               {days}
  POST /api/account/recovery              {auth}  復旧キーを作り直す
  GET  /api/account/log                   本人のログインの記録（本人のユーザーIDへの復旧の失敗も）
  GET  /api/account/devices               ログイン中の端末
  POST /api/account/devices/logout        {id}    1台だけログアウト
  POST /api/account/logout-others         この端末以外をすべてログアウト
  POST /api/account/withdraw              {confirm}  退会（すぐにログアウト・withdraw_days 日後に完全に削除）
  GET  /api/passkeys                      自分のパスキー
  POST /api/passkeys/options|finish|delete|rename
  POST /api/passkeys/delete-security-keys セキュリティキーをまとめて削除（2本必須のため1本ずつ消せないとき）
  GET  /api/admin/users                   管理者だけ
  GET  /api/admin/log                     気をつけたい記録（復旧・失敗・鍵の入れ替わりなど）
  POST /api/admin/users/status            {id, banned}
  POST /api/admin/users/delete            {id}
"""
import hashlib
import hmac
import ipaddress
import re
import secrets
import sqlite3
import time
from datetime import datetime
from functools import wraps

from flask import Blueprint, current_app, g, jsonify, request, session
from webauthn import (generate_authentication_options, generate_registration_options, options_to_json,
                      verify_authentication_response, verify_registration_response)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.structs import (AuthenticatorSelectionCriteria, AuthenticatorTransport,
                                      PublicKeyCredentialDescriptor, PublicKeyCredentialHint,
                                      ResidentKeyRequirement, UserVerificationRequirement)

from . import ids, store
from .store import epoch, now_text

bp = Blueprint("pkvault2", __name__)
EXT = "pkvault2"
SAFE = ("GET", "HEAD", "OPTIONS")
TOUCH_EVERY = 60          # 最後に使った時刻は1分ごとにだけ書き換える
CHALLENGE_TTL = 300
PROVIDERS = {
    "ea9b8d66-4d01-1d21-3ce4-b6b48cb575d4": "Google パスワード マネージャー",
    "adce0002-35bc-c60a-648b-0b25f1f05503": "Mac の Chrome",
    "fbfc3007-154e-4ecc-8c0b-6e020557d7bd": "iCloud キーチェーン",
    "dd4ec289-e01d-41c9-bb89-70fa845d4bf2": "iCloud キーチェーン",
    "08987058-cadc-4b81-b6e1-30de50dcbe96": "Windows Hello",
    "9ddd1817-af5a-4672-a2b9-3e3dd95000a9": "Windows Hello",
    "6028b017-b1d4-4c02-b4b3-afcdafc96bb2": "Windows Hello",
    "53414d53-554e-4700-0000-000000000000": "Samsung Pass",
    "bada5566-a7aa-401f-bd96-45619a55120d": "1Password",
    "d548826e-79b4-db40-a3d8-11116f7e8349": "Bitwarden",
}
HINTS = {"hybrid": PublicKeyCredentialHint.HYBRID, "client-device": PublicKeyCredentialHint.CLIENT_DEVICE,
         "security-key": PublicKeyCredentialHint.SECURITY_KEY}

UNAVAILABLE = "この場所ではパスキーを使えません。{} で開いてください。"
TOO_MANY = "失敗が続いたので、数分待ってからもう一度お試しください。"
TOO_LONG = "時間がたちすぎました。もう一度お試しください。"
NOT_REGISTERED = "このパスキーは登録されていません。"
REAUTH = "先に今のパスキーで確かめてください。"
NO_RECOVERY = "復旧キーを用意できませんでした。もう一度お試しください。"


# ---------------------------------------------------------------- 土台

def kit():
    return current_app.extensions[EXT]


def cfg():
    return kit().config


def db():
    """この要求の DB の接続。書く要求は最初に書き込みの鍵を取る（初期設定コードを2人が同時に使う、などを防ぐ）"""
    if "_pkv_db" not in g:
        g._pkv_db = store.connect(kit().db_path)
        if request.method not in SAFE:
            g._pkv_db.execute("BEGIN IMMEDIATE")
    return g._pkv_db


def close_db(_exc=None):
    conn = g.pop("_pkv_db", None)
    if conn is not None:
        conn.close()  # 確定していない書き込みは取り消される


def body():
    d = request.get_json(silent=True)
    return d if isinstance(d, dict) else {}


def jstr(d, key, limit=300):
    v = d.get(key)
    return v[:limit] if isinstance(v, str) else ""


def json_text(text):
    return current_app.response_class(text, mimetype="application/json")


def setting(key):
    r = db().execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return r["value"] if r else None


def needs_setup():
    return setting("setup_code") is not None


def user_row(uid):
    return db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()


# ---------------------------------------------------------------- 接続元と回数

def client_net():
    """回数制限の単位。IPv6 は1契約に /64 がまるごと割り当てられるので、/64 でまとめる"""
    h = cfg().client_ip_header
    ip = (request.headers.get(h) if h else None) or request.remote_addr or ""
    try:
        a = ipaddress.ip_address(ip.strip())
    except ValueError:
        return ip
    return str(ipaddress.ip_network(f"{a}/64", strict=False)) if a.version == 6 else str(a)


def log(event, uid=None, net=None):
    db().execute("INSERT INTO auth_log(at,event,user_id,net,ua) VALUES(?,?,?,?,?)",
                 (epoch(), event, uid, client_net() if net is None else net, (request.headers.get("User-Agent") or "")[:200]))


def count(event, seconds, net=None):
    q, p = "SELECT COUNT(*) FROM auth_log WHERE event=? AND at>=?", [event, epoch() - seconds]
    if net is not None:
        q += " AND net=?"
        p.append(net)
    return db().execute(q, p).fetchone()[0]


def too_many_fails():
    return count("fail", 600, client_net()) >= cfg().fail_10min


def fail(message, code=401, event="fail"):
    """失敗を記録して確定する（回数制限に使う）。総当たりを遅くするため少し待つ"""
    log(event)
    db().commit()
    time.sleep(0.3)
    return jsonify(error=message), code


# ---------------------------------------------------------------- 紐づけ先（RP ID）

def request_host():
    return (request.host or "").rsplit(":", 1)[0].strip("[]").lower()


def allowed_host():
    """rp_id を決めたら、そのドメインと localhost 以外の名前（LAN の IP など）では開かない"""
    rid = (cfg().rp_id or "").lower()
    return not rid or request_host() in (rid, "localhost", "127.0.0.1", "::1")


def rp_id():
    """ドメインを決めたら、パスキーはそのドメインでだけ使う（localhost で初期設定してしまい、
    本当に使うドメインで1本も使えなくなる、ということが起きないように）。決めていない開発のときだけ localhost"""
    rid = (cfg().rp_id or "").lower()
    host = request_host()
    if rid:
        return rid if host == rid else None
    return "localhost" if host == "localhost" else None  # IP アドレスなどではパスキーは使えない


def expected_origin():
    rid = (cfg().rp_id or "").lower()
    return f"https://{rid}" if rid and rp_id() == rid else f"{request.scheme}://{request.host}"


def passkey_available():
    return rp_id() is not None


def address():
    rid = cfg().rp_id
    if rid:
        return f"https://{rid}"
    tail = (request.host or "").split("]")[-1]  # [::1]:5200 → :5200
    port = tail.rsplit(":", 1)[1] if ":" in tail else ""
    return f"http://localhost{':' + port if port else ''}"


def unavailable():
    return jsonify(error=UNAVAILABLE.format(address())), 400


# ---------------------------------------------------------------- ログインを保つ期間

def days_of(u):
    c = cfg()
    v = u["session_days"] if u is not None else None
    return v if v in c.session_choices else c.session_default


def apply_days(days):
    """この端末のクッキーを、選んだ期間に合わせる（毎回＝ブラウザーを閉じると消える）"""
    if session.permanent != (days > 0):
        session.permanent = days > 0
    if session.get("ttl") != days:
        session["ttl"] = days


# ---------------------------------------------------------------- 割符（端末ごとのログイン）

def sid_hash(token):
    return hashlib.sha256(("pkvault2-session:" + token).encode()).hexdigest()


def _token_row():
    """この端末の割符の行（ふつうのログインも復旧モードも）。期限は呼ぶ側で確かめる"""
    if "_pkv_tok" in g:
        return g._pkv_tok
    row = None
    token = session.get("sid")
    if isinstance(token, str) and 20 <= len(token) <= 100:
        row = db().execute(
            "SELECT s.id, s.user_id, s.passkey_id, s.scope, s.created, s.last_seen, u.name, u.is_admin, u.session_days "
            "FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.id=? AND u.banned=0", (sid_hash(token),)).fetchone()
    g._pkv_tok = row
    return row


def session_row():
    """ふつうのログインの割符（期限の中・使ったパスキーがまだある・利用停止でない）。無ければ None"""
    if "_pkv_row" in g:
        return g._pkv_row
    c, r, row = cfg(), _token_row(), None
    if r and r["scope"] == "full":
        days = days_of(r)
        idle = (days or c.every_time_idle_days) * 86400
        fresh = r["last_seen"] >= epoch() - idle and r["created"] >= epoch() - c.session_max_days * 86400
        has_key = db().execute("SELECT 1 FROM passkeys WHERE id=? AND user_id=? AND pending=0", (r["passkey_id"], r["user_id"])).fetchone()
        row = r if fresh and has_key else None
    g._pkv_row = row
    return row


def recovery_row():
    """復旧モードの割符（15分の中だけ）"""
    r = _token_row()
    if r and r["scope"] == "recovery" and r["created"] >= epoch() - cfg().recovery_ttl:
        return r
    return None


def logged_in():
    return session_row() is not None


def current_user():
    """ログイン中の人 {id, name, admin}。ログインしていなければ None（復旧モードも None）"""
    r = session_row()
    return dict(id=r["user_id"], name=r["name"], admin=bool(r["is_admin"])) if r else None


def touch():
    """使ったので期限を延ばす（1分に1回だけ）。クッキーの残り方も、選んだ期間に合わせる（ほかの端末で変えたときも）"""
    r = session_row()
    if not r:
        return
    apply_days(days_of(r))
    if epoch() - int(r["last_seen"]) >= TOUCH_EVERY:
        db().execute("UPDATE sessions SET last_seen=? WHERE id=?", (epoch(), r["id"]))
        if request.method in SAFE:  # 書く要求なら、その要求の確定にまとめる（途中で鍵を手放さない）
            db().commit()
        session["t"] = epoch()  # クッキーを作り直して、端末側の期限も延ばす


def start_session(user_id, passkey_id, scope="full"):
    old = session.get("sid")
    if isinstance(old, str):
        db().execute("DELETE FROM sessions WHERE id=?", (sid_hash(old),))
    token = secrets.token_urlsafe(32)
    now = epoch()
    db().execute("INSERT INTO sessions(id,user_id,passkey_id,scope,created,last_seen,ua) VALUES(?,?,?,?,?,?,?)",
                 (sid_hash(token), user_id, passkey_id, scope, now, now, request.headers.get("User-Agent", "")[:200]))
    db().execute("DELETE FROM sessions WHERE last_seen<?", (now - cfg().session_max_days * 86400,))
    if scope == "full":
        db().execute("UPDATE users SET last_login=? WHERE id=?", (now_text(), user_id))
    session.clear()  # セッション固定攻撃を防ぐため、作り直す
    session["sid"] = token
    session["t"] = session["auth_at"] = now
    apply_days(days_of(user_row(user_id)) if scope == "full" else 0)
    for k in ("_pkv_tok", "_pkv_row"):
        g.pop(k, None)


def end_session():
    token = session.get("sid")
    if isinstance(token, str):
        db().execute("DELETE FROM sessions WHERE id=?", (sid_hash(token),))
        db().commit()
    session.clear()
    for k in ("_pkv_tok", "_pkv_row"):
        g.pop(k, None)


def recently_verified():
    return logged_in() and epoch() - int(session.get("auth_at", 0)) <= cfg().reauth_seconds


def guard(admin=False, recent=False):
    """使える人を決める印。ログインしていなければ 401、管理者でなければ 404（ある・ないを見せない）、
    直近の確認がなければ 403 reauth（端末はパスキーで確かめてやり直す）"""
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            u = current_user()
            if not u:
                return jsonify(error="login"), 401
            if admin and not u["admin"]:
                return jsonify(error="not found"), 404
            if recent and not recently_verified():
                return jsonify(error=REAUTH, reauth=True), 403
            g.user = u
            return fn(*a, **kw)
        return wrapper
    return deco


# ---------------------------------------------------------------- チャレンジ（1回だけ）

def put_challenge(kind, challenge, **extra):
    session["chal"] = dict(k=kind, c=bytes_to_base64url(challenge), t=epoch(), **extra)


def take_challenge(kind):
    ch = session.pop("chal", None)
    if not isinstance(ch, dict) or ch.get("k") != kind or epoch() - int(ch.get("t", 0)) > CHALLENGE_TTL:
        return None
    try:  # 1回使ったチャレンジはサーバーにも残し、同じ答えの送り直しを拒む
        db().execute("INSERT INTO used_challenges(token, at) VALUES(?,?)", (str(ch.get("c")), epoch()))
    except sqlite3.IntegrityError:
        return None
    return ch


# ---------------------------------------------------------------- パスキーの道具

def cred_of(d):
    c = d.get("credential") if isinstance(d, dict) else None
    return c if isinstance(c, dict) else {}


def transports(row):
    out = []
    for t in (row["transports"] or "").split(","):
        try:
            out.append(AuthenticatorTransport(t))
        except ValueError:
            pass
    return out or None


def device_name(cred, aaguid):
    provider = PROVIDERS.get((aaguid or "").lower())
    if provider:
        return provider
    resp = cred.get("response") if isinstance(cred.get("response"), dict) else {}
    tr = resp.get("transports") if isinstance(resp.get("transports"), list) else []
    if cred.get("authenticatorAttachment") == "cross-platform" and "hybrid" in tr:
        return "スマホ（QR）"
    ua = request.headers.get("User-Agent", "")
    for key, name in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Macintosh", "Mac"),
                      ("Windows", "Windows"), ("CrOS", "Chromebook"), ("Linux", "Linux")):
        if key in ua:
            return name
    return "パスキー"


def registration_options(name, handle_b64, hint, user_id=None):
    rid = rp_id()
    existing = db().execute("SELECT id, transports FROM passkeys WHERE user_id=? AND rp_id=?", (user_id, rid)).fetchall() \
        if user_id else []
    return generate_registration_options(
        rp_id=rid, rp_name=cfg().app_name, user_name=name, user_display_name=name,
        user_id=base64url_to_bytes(handle_b64),
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,             # 名前を入れずにログインできる
            user_verification=UserVerificationRequirement.REQUIRED),  # 生体認証や PIN を必須
        exclude_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(r["id"]), transports=transports(r))
                             for r in existing],
        hints=[HINTS[hint]] if isinstance(hint, str) and hint in HINTS else None)


def verify_new(cred, challenge):
    return verify_registration_response(
        credential=cred, expected_challenge=base64url_to_bytes(challenge),
        expected_rp_id=rp_id(), expected_origin=expected_origin(), require_user_verification=True)


def cred_transports(cred):
    resp = cred.get("response") if isinstance(cred.get("response"), dict) else {}
    tr = resp.get("transports") if isinstance(resp.get("transports"), list) else []
    return [t for t in tr if isinstance(t, str)]


def is_security_key(cred):
    """物理のセキュリティキー（USB・NFC など。スマホの QR やこの端末のものは除く）"""
    tr = set(cred_transports(cred))
    return cred.get("authenticatorAttachment") == "cross-platform" and "hybrid" not in tr and "internal" not in tr


def store_passkey(user_id, cred, v, kind="", pending=False):
    aaguid = str(v.aaguid or "")
    name = "セキュリティキー" if kind == "security-key" and not PROVIDERS.get(aaguid.lower()) else device_name(cred, aaguid)
    pid = bytes_to_base64url(v.credential_id)
    db().execute("INSERT INTO passkeys(id,user_id,public_key,sign_count,transports,name,aaguid,kind,pending,rp_id,backed_up,created) "
                 "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                 (pid, user_id, v.credential_public_key, v.sign_count, ",".join(cred_transports(cred))[:200], name[:40],
                  aaguid, kind, 1 if pending else 0, rp_id(), 1 if v.credential_backed_up else 0, now_text()))
    return pid, name


def clean_name(raw):
    """ユーザー名は自由（日本語・記号も可）。空白をまとめ、制御文字は入れさせない"""
    name = re.sub(r"\s+", " ", raw or "").strip()
    if not name:
        return None, "ユーザー名を入れてください。"
    if len(name) > cfg().name_max:
        return None, f"ユーザー名は{cfg().name_max}文字までにしてください。"
    if re.search(r"[\x00-\x1f\x7f​-‏‪-‮⁦-⁩]", name):
        return None, "ユーザー名に使えない文字が入っています。"
    return name, None


def recovery_auth_of(d):
    a = jstr(d, "recovery_auth", 64)
    return a if ids.AUTH_RE.match(a) else None


def create_account(ch, d, is_admin):
    """チャレンジに入れたユーザー名と識別子でアカウントを作り、パスキー・ユーザーID・復旧キーを用意してログインする。
    成功なら (None, ユーザーID)、失敗なら (応答, None)"""
    auth = recovery_auth_of(d)
    if not auth:
        db().commit()
        return (jsonify(error=NO_RECOVERY), 400), None
    cred = cred_of(d)
    try:
        v = verify_new(cred, ch["c"])
    except Exception as e:  # noqa: BLE001 — 細かい理由は端末に返さず、サーバーの記録にだけ残す
        current_app.logger.warning("passkey registration failed: %s", type(e).__name__)
        return fail("パスキーを登録できませんでした。もう一度お試しください。", 400), None
    cur = db().execute("INSERT INTO users(handle,name,is_admin,session_days,created) VALUES(?,?,?,?,?)",
                       (ch["handle"], ch["name"], 1 if is_admin else 0, cfg().session_default, now_text()))
    uid = cur.lastrowid
    try:
        pid, _pname = store_passkey(uid, cred, v, kind="security-key" if is_security_key(cred) else "")
    except sqlite3.IntegrityError:
        db().rollback()
        return (jsonify(error="このパスキーはもう登録されています。"), 409), None
    code = ids.assign_user_id(db(), uid)
    ids.put_recovery(db(), uid, auth, now_text())
    log("setup" if is_admin else "register", uid)
    start_session(uid, pid)
    return None, code


# ---------------------------------------------------------------- 状態

@bp.get("/api/auth/state")
def auth_state():
    setup = needs_setup()
    return jsonify(loggedIn=logged_in(), user=current_user(), setup=setup, available=passkey_available(),
                   address=address(), register=bool(cfg().open_registration and not setup),
                   recovery=recovery_row() is not None)


# ---------------------------------------------------------------- 初期設定（最初の管理者）

@bp.post("/api/auth/setup/options")
def setup_options():
    """初期設定が済んだあとは、ない場所と同じ答え（窓口があることも分からないように）"""
    if not needs_setup():
        return jsonify(error="not found"), 404
    if not passkey_available():
        return unavailable()
    if too_many_fails():
        return jsonify(error=TOO_MANY), 429
    d = body()
    if not hmac.compare_digest(store.setup_hash(current_app.secret_key, jstr(d, "code", 40)), setting("setup_code") or ""):
        return fail("初期設定コードが違います。")
    name, bad = clean_name(jstr(d, "name", 100))
    if bad:
        db().commit()
        return jsonify(error=bad), 400
    handle = bytes_to_base64url(secrets.token_bytes(32))
    opts = registration_options(name, handle, d.get("hint"))
    put_challenge("setup", opts.challenge, name=name, handle=handle)
    db().commit()
    return json_text(options_to_json(opts))


@bp.post("/api/auth/setup/finish")
def setup_finish():
    if not needs_setup():  # 書き込みの鍵を持ってから確かめるので、2人同時に管理者にはなれない
        return jsonify(error="not found"), 404
    ch = take_challenge("setup")
    if not ch:
        db().commit()
        return jsonify(error=TOO_LONG), 400
    err, code = create_account(ch, body(), is_admin=True)
    if err:
        return err
    db().execute("DELETE FROM settings WHERE key='setup_code'")
    db().commit()
    store.remove_setup_file(kit().data_dir)  # 打ち込んだコードは、登録が済んだらファイルごと消える
    return jsonify(ok=True, user=current_user(), user_id=code)


# ---------------------------------------------------------------- 新規登録（だれでも）

@bp.post("/api/auth/register/options")
def register_options():
    c = cfg()
    if not c.open_registration or needs_setup():
        return jsonify(error="not found"), 404
    if not passkey_available():
        return unavailable()
    if count("register", 3600, client_net()) >= c.register_net_hour or count("register", 3600) >= c.register_global_hour:
        return jsonify(error="短時間に登録が続いています。しばらく待ってからお試しください。"), 429
    d = body()
    name, bad = clean_name(jstr(d, "name", 100))
    if bad:
        return jsonify(error=bad), 400
    handle = bytes_to_base64url(secrets.token_bytes(32))
    opts = registration_options(name, handle, d.get("hint"))
    put_challenge("register", opts.challenge, name=name, handle=handle)
    db().commit()
    return json_text(options_to_json(opts))


@bp.post("/api/auth/register/finish")
def register_finish():
    if not cfg().open_registration or needs_setup():
        return jsonify(error="not found"), 404
    ch = take_challenge("register")
    if not ch:
        db().commit()
        return jsonify(error=TOO_LONG), 400
    err, code = create_account(ch, body(), is_admin=False)
    if err:
        return err
    db().commit()
    return jsonify(ok=True, user=current_user(), user_id=code)


# ---------------------------------------------------------------- ログイン（ログイン中なら本人確認）

@bp.post("/api/auth/passkey/options")
def login_options():
    if not passkey_available():
        return unavailable()
    allow = []
    if logged_in():  # 本人確認のときは、自分のパスキーだけを出す
        allow = [PublicKeyCredentialDescriptor(id=base64url_to_bytes(r["id"]), transports=transports(r))
                 for r in db().execute("SELECT id, transports FROM passkeys WHERE user_id=? AND rp_id=? AND pending=0",
                                       (session_row()["user_id"], rp_id()))]
    opts = generate_authentication_options(rp_id=rp_id(), allow_credentials=allow or None,
                                           user_verification=UserVerificationRequirement.REQUIRED)
    put_challenge("auth", opts.challenge)
    db().commit()
    return json_text(options_to_json(opts))


@bp.post("/api/auth/passkey/verify")
def login_verify():
    if too_many_fails():
        return jsonify(error=TOO_MANY), 429
    ch = take_challenge("auth")
    if not ch:
        db().commit()
        return jsonify(error=TOO_LONG), 400
    cred = cred_of(body())
    row = db().execute("SELECT p.*, u.handle, u.banned, u.delete_after FROM passkeys p JOIN users u ON u.id=p.user_id "
                       "WHERE p.id=? AND p.rp_id=? AND p.pending=0", (jstr(cred, "id"), rp_id())).fetchone()
    me = session_row()
    if not row or (me and row["user_id"] != me["user_id"]):
        return fail(NOT_REGISTERED)
    resp = cred.get("response") if isinstance(cred.get("response"), dict) else {}
    handle = resp.get("userHandle")
    try:
        if handle and base64url_to_bytes(handle) != base64url_to_bytes(row["handle"]):
            return fail(NOT_REGISTERED)
        v = verify_authentication_response(
            credential=cred, expected_challenge=base64url_to_bytes(ch["c"]), expected_rp_id=rp_id(),
            expected_origin=expected_origin(), credential_public_key=row["public_key"],
            credential_current_sign_count=row["sign_count"], require_user_verification=True)
    except Exception as e:  # noqa: BLE001
        current_app.logger.warning("passkey login failed: %s", type(e).__name__)
        return fail("パスキーを確かめられませんでした。もう一度お試しください。")
    if row["banned"]:
        db().commit()
        return jsonify(error="このアカウントは利用停止中です。"), 403
    db().execute("UPDATE passkeys SET sign_count=?, last_used=? WHERE id=?", (v.new_sign_count, now_text(), row["id"]))
    cancelled = False
    if me:  # ログイン中のもう一度の確認（重要な操作の前）
        session["auth_at"] = session["t"] = epoch()
    else:
        if row["delete_after"]:  # 退会の手続き中に本人がパスキーでログインしたら、退会を取り消す
            db().execute("UPDATE users SET delete_after=NULL WHERE id=?", (row["user_id"],))
            log("withdraw:cancel", row["user_id"])
            cancelled = True
        log("login", row["user_id"])
        start_session(row["user_id"], row["id"])
    db().commit()
    return jsonify(ok=True, user=current_user(), withdraw_cancelled=cancelled)


@bp.post("/api/auth/logout")
def logout():
    end_session()
    return jsonify(ok=True)


# ---------------------------------------------------------------- 復旧（ユーザーID＋復旧キー）

def pow_bits():
    """攻撃が増えるほど作業証明を難しくする"""
    n = count("fail:recover", 3600)
    return cfg().pow_bits + (5 if n >= 200 else 3 if n >= 50 else 0)


@bp.get("/api/auth/pow")
def pow_challenge():
    bits = pow_bits()
    return jsonify(token=ids.pow_token(bits), bits=bits)


@bp.post("/api/auth/recover")
def recover():
    """ユーザーID＋復旧キーで「復旧モード」に入る。できるのは新しいパスキーの登録だけ（15分）"""
    c, d, net = cfg(), body(), client_net()
    # 1) 大規模な攻撃中は受付を止める  2) ネットワーク単位の制限  3) 作業証明  4) ID 単位の制限
    if count("fail:recover", 3600) >= c.recover_global_hour:
        return jsonify(error="ただいま復旧の受付を一時止めています。しばらくしてからお試しください。"), 503
    if count("fail:recover", 900, net) >= c.recover_net_15min or count("fail:recover", 86400, net) >= c.recover_net_day:
        return jsonify(error=TOO_MANY), 429
    if not ids.pow_ok(db(), d.get("pow_token"), d.get("pow_nonce"), pow_bits()):
        db().commit()
        return jsonify(error="確認の計算が合いませんでした。もう一度お試しください。", pow=True), 400
    uid_h = ids.uid_lookup_hash(jstr(d, "user_id", 64))
    acct = "uid:" + uid_h[:16]  # ID ごとの失敗は、ネットワークの欄に印を入れて数える
    if count("fail:recover:id", 3600, acct) >= c.recover_account_hour:
        db().commit()
        return jsonify(error="このユーザーIDの復旧は、失敗が続いたため1時間止めています。"), 429
    u = db().execute("SELECT * FROM users WHERE uid_hash=?", (uid_h,)).fetchone()
    if not ids.recovery_ok(u, jstr(d, "auth", 64)):
        log("fail:recover:id", net=acct)
        return fail("ユーザーIDか復旧キーが違います。", event="fail:recover")
    if u["banned"]:
        db().commit()
        return jsonify(error="このアカウントは利用停止中です。"), 403
    start_session(u["id"], "", scope="recovery")
    log("recovery:start", u["id"])
    db().commit()
    return jsonify(ok=True, name=u["name"], minutes=c.recovery_ttl // 60, withdrawing=bool(u["delete_after"]))


def recovery_guard(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        r = recovery_row()
        if not r:
            return jsonify(error="復旧の時間が切れました。もう一度ユーザーIDと復旧キーを入れてください。"), 401
        g.recovery = r
        return fn(*a, **kw)
    return wrapper


@bp.post("/api/recovery/passkey/options")
@recovery_guard
def recovery_passkey_options():
    if not passkey_available():
        return unavailable()
    u = user_row(g.recovery["user_id"])
    opts = registration_options(u["name"], u["handle"], body().get("hint"), user_id=u["id"])
    put_challenge("recovery", opts.challenge)
    db().commit()
    return json_text(options_to_json(opts))


@bp.post("/api/recovery/passkey/finish")
@recovery_guard
def recovery_passkey_finish():
    """新しいパスキーを登録し、新しい復旧キーを預かる（前の復旧キーは使用済み）。ほかの端末はすべてログアウト"""
    ch = take_challenge("recovery")
    if not ch:
        db().commit()
        return jsonify(error=TOO_LONG), 400
    d = body()
    auth = recovery_auth_of(d)
    if not auth:
        db().commit()
        return jsonify(error=NO_RECOVERY), 400
    cred = cred_of(d)
    try:
        v = verify_new(cred, ch["c"])
    except Exception as e:  # noqa: BLE001
        current_app.logger.warning("passkey recovery failed: %s", type(e).__name__)
        db().commit()
        return jsonify(error="パスキーを登録できませんでした。もう一度お試しください。"), 400
    uid = g.recovery["user_id"]
    try:
        pid, _name = store_passkey(uid, cred, v, kind="security-key" if is_security_key(cred) else "")
    except sqlite3.IntegrityError:
        db().rollback()
        return jsonify(error="このパスキーはもう登録されています。"), 409
    ids.put_recovery(db(), uid, auth, now_text())
    db().execute("UPDATE users SET delete_after=NULL WHERE id=?", (uid,))  # 退会の手続き中なら取り消す
    db().execute("DELETE FROM sessions WHERE user_id=?", (uid,))  # ほかの端末（盗まれたかもしれない端末も）をすべてログアウト
    log("recovery:done", uid)
    start_session(uid, pid)
    db().commit()
    return jsonify(ok=True, user=current_user(), user_id=ids.user_code(user_row(uid)))


# ---------------------------------------------------------------- 自分（アカウント）

@bp.get("/api/account")
@guard()
def account():
    u = user_row(g.user["id"])
    code = ids.user_code(u, db())
    if code != ids.user_code(u):  # 付け直したとき（secret.key を作り直したあとなど）
        db().commit()
        u = user_row(g.user["id"])
    return jsonify(name=u["name"], user_id=code, admin=bool(u["is_admin"]), session_days=days_of(u),
                   session_choices=list(cfg().session_choices), recovery_created=u["recovery_created"],
                   created=u["created"], name_max=cfg().name_max, withdraw_days=cfg().withdraw_days)


@bp.post("/api/account/name")
@guard()
def rename_account():
    """ユーザー名はいつでも変えてよい（復旧にはユーザーIDを使うので、名前が変わっても困らない）"""
    name, bad = clean_name(jstr(body(), "name", 100))
    if bad:
        return jsonify(error=bad), 400
    db().execute("UPDATE users SET name=? WHERE id=?", (name, g.user["id"]))
    log("account:rename", g.user["id"])
    db().commit()
    return jsonify(ok=True, name=name)


def device_label(ua):
    """ログイン中の端末の表示名（ブラウザーの名乗りから。目安）"""
    ua = ua or ""
    os_ = next((n for k, n in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Windows", "Windows"),
                                ("Macintosh", "Mac"), ("CrOS", "Chromebook"), ("Linux", "Linux")) if k in ua), "")
    br = next((n for k, n in (("Edg/", "Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"), ("CriOS/", "Chrome"),
                               ("Chrome/", "Chrome"), ("Safari/", "Safari")) if k in ua), "")
    return " の ".join(x for x in (os_, br) if x) or "不明な端末"


@bp.get("/api/account/devices")
@guard()
def account_devices():
    """ログイン中の端末の一覧（割符の鍵そのものは出さない。id は鍵の指紋なので、ここから鍵は分からない）"""
    c, me = cfg(), session_row()
    rows = db().execute("SELECT s.id, s.ua, s.created, s.last_seen, p.name AS passkey FROM sessions s "
                        "LEFT JOIN passkeys p ON p.id=s.passkey_id WHERE s.user_id=? AND s.scope='full' "
                        "AND s.created>=? ORDER BY s.last_seen DESC",
                        (g.user["id"], epoch() - c.session_max_days * 86400)).fetchall()
    idle = (days_of(user_row(g.user["id"])) or c.every_time_idle_days) * 86400
    out = [dict(id=r["id"], name=device_label(r["ua"]), passkey=r["passkey"] or "", created=r["created"],
                last_seen=r["last_seen"], current=r["id"] == me["id"]) for r in rows if r["last_seen"] >= epoch() - idle]
    return jsonify(items=out)


# 本人に見せる記録の種類（失敗の記録のうち、本人のユーザーIDへの復旧の失敗も見せる）
OWN_EVENTS = ("login", "register", "setup", "recovery:start", "recovery:done", "recovery:regen", "passkey:add",
              "passkey:add:pending", "passkey:delete", "device:logout", "logout-others", "withdraw", "withdraw:cancel",
              "account:rename", "uid:reassign")
# 管理者が1人ずつ見る記録：本人の記録＋管理者がその人にしたこと
ADMIN_USER_EVENTS = OWN_EVENTS + ("admin:ban", "admin:unban")
# 管理画面の「全体の記録」：どの利用者にも結びつかないもの（存在しないIDへの失敗・サーバーの出来事・削除）
WATCH_EVENTS = ("fail:recover", "fail", "secret:changed", "admin:delete")


@bp.get("/api/account/log")
@guard()
def account_log():
    """本人のログインの記録（最新の100件）。本人のユーザーIDへの復旧の失敗（だれかが試した）も入れる。
    接続元は本人の操作のものだけを出す（失敗の記録の接続元は出さない）"""
    return jsonify(items=user_log(user_row(g.user["id"]), OWN_EVENTS), keep_days=store.LOG_KEEP_DAYS)


def user_log(u, events, limit=100):
    """1人分の記録（新しい順）。その人のユーザーIDへの復旧の失敗も入れるが、試した側の接続元・端末は出さない"""
    marker = "uid:" + (u["uid_hash"] or "")[:16]
    rows = db().execute(
        "SELECT at, event, net, ua FROM auth_log WHERE (user_id=? AND event IN (%s)) OR (event='fail:recover:id' AND net=?) "
        "ORDER BY id DESC LIMIT ?" % ",".join("?" * len(events)), (u["id"], *events, marker, limit)).fetchall()
    out = []
    for r in rows:
        # 本人の操作だけ接続元・端末を出す（復旧を試した側、利用停止などをした管理者のものは出さない）
        mine = r["event"] != "fail:recover:id" and not r["event"].startswith("admin:")
        out.append(dict(at=r["at"], event="recovery:failed" if r["event"] == "fail:recover:id" else r["event"],
                        net=r["net"] if mine else "", device=device_label(r["ua"]) if mine and r["ua"] else ""))
    return out


@bp.get("/api/admin/log")
@guard(admin=True)
def admin_log():
    """管理者向け：全体の記録（どの利用者にも結びつかないもの・最新の200件）と、この24時間の数"""
    rows = db().execute(
        "SELECT a.at, a.event, a.user_id, a.net, a.ua, u.name FROM auth_log a LEFT JOIN users u ON u.id=a.user_id "
        "WHERE a.event IN (%s) OR a.event LIKE 'purge:%%' ORDER BY a.id DESC LIMIT 200" % ",".join("?" * len(WATCH_EVENTS)),
        WATCH_EVENTS).fetchall()
    items = [dict(at=r["at"], event=r["event"], user=r["name"] or "", user_id=r["user_id"],
                  net="" if (r["net"] or "").startswith("uid:") else r["net"], device=device_label(r["ua"]) if r["ua"] else "")
             for r in rows]
    day = epoch() - 86400
    counts = {e: db().execute("SELECT COUNT(*) FROM auth_log WHERE event=? AND at>=?", (e, day)).fetchone()[0]
              for e in ("fail", "fail:recover", "recovery:done")}
    return jsonify(items=items, last24h=counts)


@bp.post("/api/account/devices/logout")
@guard(recent=True)
def account_device_logout():
    """1台だけログアウトさせる（その端末の割符を消す）"""
    sid = jstr(body(), "id", 64)
    cur = db().execute("DELETE FROM sessions WHERE id=? AND user_id=?", (sid, g.user["id"]))
    if not cur.rowcount:
        return jsonify(error="端末が見つかりません。"), 404
    own = sid == session_row()["id"]
    log("device:logout", g.user["id"])
    db().commit()
    if own:
        session.clear()
    return jsonify(ok=True, own=own)


@bp.post("/api/account/logout-others")
@guard(recent=True)
def logout_others():
    """この端末以外を、すべてログアウトさせる"""
    n = db().execute("DELETE FROM sessions WHERE user_id=? AND id<>?", (g.user["id"], session_row()["id"])).rowcount
    log("logout-others", g.user["id"])
    db().commit()
    return jsonify(ok=True, count=n)


@bp.post("/api/account/withdraw")
@guard(recent=True)
def withdraw():
    """退会：すぐにすべての端末でログアウトし、withdraw_days 日後に完全に削除。それまでにパスキーでログインすれば取り消せる。
    管理者は退会できない（管理者がいなくならないように）"""
    if g.user["admin"]:
        return jsonify(error="管理者は退会できません。"), 400
    if jstr(body(), "confirm", 20) != "withdraw":
        return jsonify(error="退会の確認ができませんでした。"), 400
    until = datetime.fromtimestamp(epoch() + cfg().withdraw_days * 86400).isoformat(timespec="seconds")
    db().execute("UPDATE users SET delete_after=? WHERE id=?", (until, g.user["id"]))
    db().execute("DELETE FROM sessions WHERE user_id=?", (g.user["id"],))
    log("withdraw", g.user["id"])
    db().commit()
    session.clear()
    return jsonify(ok=True, delete_after=until, days=cfg().withdraw_days)


@bp.post("/api/account/session")
@guard()
def set_session_days():
    days = body().get("days")
    if type(days) is not int or days not in cfg().session_choices:
        return jsonify(error="選べる期間から選んでください。"), 400
    u = user_row(g.user["id"])
    if days_of(u) == 0 and days > 0 or days > days_of(u) > 0:  # 延ばすときは、パスキーで確かめてから
        if not recently_verified():
            return jsonify(error=REAUTH, reauth=True), 403
    db().execute("UPDATE users SET session_days=? WHERE id=?", (days, u["id"]))
    apply_days(days)
    db().commit()
    return jsonify(ok=True, session_days=days)


@bp.post("/api/account/recovery")
@guard(recent=True)
def regen_recovery():
    auth = jstr(body(), "auth", 64)
    if not ids.AUTH_RE.match(auth):
        return jsonify(error=NO_RECOVERY), 400
    ids.put_recovery(db(), g.user["id"], auth, now_text())
    log("recovery:regen", g.user["id"])
    db().commit()
    return jsonify(ok=True, user_id=ids.user_code(user_row(g.user["id"]), db()))


# ---------------------------------------------------------------- 自分のパスキー

def passkey_rows(uid):
    return db().execute("SELECT id, name, kind, pending, rp_id, backed_up, created, last_used FROM passkeys WHERE user_id=? "
                        "ORDER BY created", (uid,)).fetchall()


@bp.get("/api/passkeys")
@guard()
def list_passkeys():
    return jsonify(items=[dict(r) for r in passkey_rows(g.user["id"])], current=session_row()["passkey_id"],
                   recent=recently_verified(), available=passkey_available())


@bp.post("/api/passkeys/options")
@guard(recent=True)
def add_options():
    if not passkey_available():
        return unavailable()
    u = user_row(g.user["id"])
    opts = registration_options(u["name"], u["handle"], body().get("hint"), user_id=u["id"])
    put_challenge("add", opts.challenge)
    db().commit()
    return json_text(options_to_json(opts))


@bp.post("/api/passkeys/finish")
@guard(recent=True)
def add_finish():
    ch = take_challenge("add")
    if not ch:
        db().commit()
        return jsonify(error=TOO_LONG), 400
    cred = cred_of(body())
    try:
        v = verify_new(cred, ch["c"])
    except Exception as e:  # noqa: BLE001
        current_app.logger.warning("passkey add failed: %s", type(e).__name__)
        db().commit()
        return jsonify(error="パスキーを登録できませんでした。もう一度お試しください。"), 400
    uid = g.user["id"]
    try:
        if not is_security_key(cred):
            _pid, name = store_passkey(uid, cred, v)
            log("passkey:add", uid)
            db().commit()
            return jsonify(ok=True, name=name)
        # 物理のセキュリティキーは2本必須：1本目は「保留」にして、2本目を登録したら両方を使えるようにする
        have = db().execute("SELECT COUNT(*) FROM passkeys WHERE user_id=? AND kind='security-key'", (uid,)).fetchone()[0]
        _pid, name = store_passkey(uid, cred, v, kind="security-key", pending=have == 0)
    except sqlite3.IntegrityError:
        db().rollback()
        return jsonify(error="このパスキーはもう登録されています。"), 409
    if have == 0:
        log("passkey:add:pending", uid)
        db().commit()
        return jsonify(ok=True, name=name, pending=True,
                       message="1本目のセキュリティキーを登録しました。もう1本登録すると、2本とも使えるようになります。")
    db().execute("UPDATE passkeys SET pending=0 WHERE user_id=? AND kind='security-key'", (uid,))
    log("passkey:add", uid)
    db().commit()
    return jsonify(ok=True, name=name, activated=True)


@bp.post("/api/passkeys/delete")
@guard(recent=True)
def delete_passkey():
    pid = jstr(body(), "id")
    rows = passkey_rows(g.user["id"])
    target = next((r for r in rows if r["id"] == pid), None)
    if not target:
        return jsonify(error="パスキーが見つかりません。"), 404
    if not target["pending"]:  # 保留（2本目を待っているセキュリティキー）はいつでも消せる
        active = [r for r in rows if not r["pending"] and r["id"] != pid]
        if not active:
            return jsonify(error="最後の1本は消せません。"), 400
        if target["kind"] == "security-key" and sum(1 for r in active if r["kind"] == "security-key") == 1:
            return jsonify(error="セキュリティキーは2本必須なので、1本だけ残すことはできません。まとめて消すか、先にもう1本足してください。",
                           sk_pair=True), 400
    own = pid == session_row()["passkey_id"]
    db().execute("DELETE FROM passkeys WHERE id=? AND user_id=?", (pid, g.user["id"]))
    db().execute("DELETE FROM sessions WHERE passkey_id=?", (pid,))  # そのパスキーでログインしていた端末の割符も消す
    log("passkey:delete", g.user["id"])
    db().commit()
    if own:
        session.clear()
    return jsonify(ok=True, own=own)


@bp.post("/api/passkeys/delete-security-keys")
@guard(recent=True)
def delete_security_keys():
    """セキュリティキーをまとめて消す（2本必須のため1本ずつ消せないとき）。ほかのパスキーが残る場合だけ"""
    uid = g.user["id"]
    others = db().execute("SELECT COUNT(*) FROM passkeys WHERE user_id=? AND kind<>'security-key' AND pending=0",
                          (uid,)).fetchone()[0]
    if not others:
        return jsonify(error="ほかのパスキーがないので、セキュリティキーをすべて消すことはできません。"), 400
    keys = [r[0] for r in db().execute("SELECT id FROM passkeys WHERE user_id=? AND kind='security-key'", (uid,))]
    own = session_row()["passkey_id"] in keys
    db().execute("DELETE FROM sessions WHERE user_id=? AND passkey_id IN "
                 "(SELECT id FROM passkeys WHERE user_id=? AND kind='security-key')", (uid, uid))
    db().execute("DELETE FROM passkeys WHERE user_id=? AND kind='security-key'", (uid,))
    log("passkey:delete", uid)
    db().commit()
    if own:
        session.clear()
    return jsonify(ok=True, own=own, count=len(keys))


@bp.post("/api/passkeys/rename")
@guard()
def rename_passkey():
    d = body()
    pid, name = jstr(d, "id"), jstr(d, "name", 200).strip()[:40]
    if not name:
        return jsonify(error="名前を入れてください。"), 400
    cur = db().execute("UPDATE passkeys SET name=? WHERE id=? AND user_id=?", (name, pid, g.user["id"]))
    db().commit()
    if not cur.rowcount:
        return jsonify(error="パスキーが見つかりません。"), 404
    return jsonify(ok=True)


# ---------------------------------------------------------------- 管理者

@bp.get("/api/admin/users")
@guard(admin=True)
def admin_users():
    rows = db().execute("SELECT u.id, u.name, u.uid_enc, u.is_admin, u.banned, u.delete_after, u.created, u.last_login, "
                        "(SELECT COUNT(*) FROM passkeys p WHERE p.user_id=u.id) AS passkeys "
                        "FROM users u ORDER BY u.id").fetchall()
    users = []
    for r in rows:
        d = {k: r[k] for k in r.keys() if k != "uid_enc"}
        d["user_id"] = ids.user_code(r, db())
        users.append(d)
    db().commit()  # 読めないユーザーIDを付け直したときのため
    return jsonify(users=users, me=g.user["id"])


@bp.get("/api/admin/users/<int:uid>/log")
@guard(admin=True)
def admin_user_log(uid):
    """管理者向け：1人分のログインの記録（最新の200件）。本人が見るものに、利用停止・再開を足したもの"""
    u = user_row(uid)
    if not u:
        return jsonify(error="利用者が見つかりません。"), 404
    return jsonify(items=user_log(u, ADMIN_USER_EVENTS, 200))


def target_user():
    uid = body().get("id")
    if not isinstance(uid, int) or isinstance(uid, bool):
        return None, (jsonify(error="利用者が見つかりません。"), 404)
    u = user_row(uid)
    if not u:
        return None, (jsonify(error="利用者が見つかりません。"), 404)
    if u["is_admin"]:  # 管理者（自分）は止めることも消すこともできない（管理者がいなくならないように）
        return None, (jsonify(error="管理者には使えません。"), 400)
    return u, None


@bp.post("/api/admin/users/status")
@guard(admin=True, recent=True)
def admin_status():
    u, err = target_user()
    if err:
        return err
    banned = body().get("banned") is True
    db().execute("UPDATE users SET banned=? WHERE id=?", (1 if banned else 0, u["id"]))
    if banned:
        db().execute("DELETE FROM sessions WHERE user_id=?", (u["id"],))  # すべての端末のログインを切る
    log("admin:ban" if banned else "admin:unban", u["id"])
    db().commit()
    return jsonify(ok=True)


@bp.post("/api/admin/users/delete")
@guard(admin=True, recent=True)
def admin_delete():
    u, err = target_user()
    if err:
        return err
    db().execute("DELETE FROM users WHERE id=?", (u["id"],))  # パスキー・割符もいっしょに消える
    log("admin:delete")
    db().commit()
    return jsonify(ok=True)
