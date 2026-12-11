# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Yu-muimi
# passkey-vault-kit-V2 — https://github.com/Yu-muimi （ライセンスの全文は LICENSE）
"""サーバーの試験（一時フォルダだけを使う）。パスキーはソフトウェアで模した認証器（attestation: none, ES256）

  python tests/test_server.py
"""
import os
import shutil
import sqlite3
import sys
import re
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from flask import Flask  # noqa: E402

from pkvault2 import Config, PasskeyKit  # noqa: E402
from softauth import SoftAuthenticator, b64, new_rcode, rauth, solve_pow, unb64  # noqa: E402

TMP = tempfile.mkdtemp(prefix="pkvault2-test-")
passed = 0


def check(cond, label):
    global passed
    if not cond:
        shutil.rmtree(TMP, ignore_errors=True)
        raise SystemExit(f"FAIL: {label}")
    passed += 1
    print("ok -", label)


def make_app(data, **kw):
    app = Flask(__name__)
    kit = PasskeyKit(app, Config(app_name="試験", data_dir=data, **kw))

    @app.get("/")
    def index():
        return kit.page("index.html")

    @app.get("/api/hello")
    @kit.login_required
    def hello():
        return kit.current_user()

    @app.post("/api/noop")
    @kit.login_required
    def noop():  # 何も書かず、確定もしない書く要求
        return {"ok": True}
    return app


CODES = {}  # 名前 → (ユーザーID, 復旧キー)


def post(c, path, data=None, **kw):
    return c.post(path, json=data if data is not None else {}, **kw)


def finish(c, path, opts, auth, name, **kw):
    rc = new_rcode()
    r = post(c, path, {"credential": auth.create(opts, **kw), "recovery_auth": rauth(rc)})
    if r.status_code == 200:
        CODES[name] = (r.get_json()["user_id"], rc)
    return r


def setup(c, auth, code, name="admin", **kw):
    r = post(c, "/api/auth/setup/options", {"code": code, "name": name})
    if r.status_code != 200:
        return r
    return finish(c, "/api/auth/setup/finish", r.get_json(), auth, name, **kw)


def register(c, auth, name, **kw):
    r = post(c, "/api/auth/register/options", {"name": name})
    if r.status_code != 200:
        return r
    return finish(c, "/api/auth/register/finish", r.get_json(), auth, name, **kw)


def login(c, auth, **kw):
    opts = post(c, "/api/auth/passkey/options").get_json()
    return post(c, "/api/auth/passkey/verify", {"credential": auth.get(opts, **kw)})


def state(c):
    return c.get("/api/auth/state").get_json()


def old_check(c):
    with c.session_transaction() as s:
        s["auth_at"] = 0


def clear_fails(db):
    db.execute("DELETE FROM auth_log WHERE event='fail'")
    db.commit()


DATA = os.path.join(TMP, "a")
app = make_app(DATA)
SETUP = Path(DATA) / "setup-code.txt"
db = sqlite3.connect(os.path.join(DATA, "pkvault2.db"))

# ---------------------------------------------------------------- ログイン前
c = app.test_client()
st = state(c)
check(st["setup"] and not st["loggedIn"] and st["available"] and not st["register"], "最初は初期設定だけ（新規登録はまだ閉じている）")
check(SETUP.exists(), "初期設定コードのファイルができる")
if os.name == "posix":  # 権限は Linux・macOS でだけ効く（GitHub の自動の試験は Linux で流れる）
    mode = lambda p: oct(os.stat(p).st_mode & 0o777)  # noqa: E731
    check(mode(DATA) == "0o700", "data フォルダーは持ち主だけが開ける（700）")
    check(all(mode(os.path.join(DATA, f)) == "0o600" for f in ("secret.key", "setup-code.txt", "pkvault2.db")),
          "secret.key・初期設定コード・DB は持ち主だけが読める（600）")
code = SETUP.read_text().strip()
check(code.replace("-", "") not in open(os.path.join(DATA, "pkvault2.db"), "rb").read().decode("latin1"), "コードの平文は DB に残らない")
r = c.get("/")
check(r.status_code == 302 and r.headers["Location"].startswith("/login?next="), "ログイン前の画面はログイン画面へ")
check(c.get("/api/hello").status_code == 401, "ログイン前はアプリの API に入れない")
check(c.get("/login").status_code == 200 and c.get("/css/app.css").status_code == 200, "ログイン画面と部品はログインなしで開ける")
check(c.get("/admin").status_code == 302, "管理画面はログイン画面へ")
check(post(c, "/api/auth/register/options", {"name": "early"}).status_code == 404, "初期設定の前は新規登録できない")
check(post(c, "/api/auth/setup/options", {"code": code}, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403,
      "ほかのサイトからの送信は断る")
check(post(c, "/api/auth/setup/options", {"code": code}, headers={"Origin": "https://evil.example"}).status_code == 403,
      "ほかのオリジンからの送信は断る")
check(c.post("/api/auth/setup/options", data="code=x", content_type="application/x-www-form-urlencoded").status_code == 415,
      "フォームの形の送信は断る")

# ---------------------------------------------------------------- 初期設定（最初の管理者）
admin = SoftAuthenticator()
check(setup(c, admin, "AAAA-BBBB-CCCC").status_code == 401, "違う初期設定コードは通らない")
check(setup(c, admin, code, "   ").status_code == 400, "ユーザー名は空にできない")
check(setup(c, admin, code, "x" * 21).status_code == 400, "ユーザー名は20文字まで")
check(setup(c, admin, code, "a‮b").status_code == 400, "ユーザー名に向きを変える文字などは使えない")
r = post(c, "/api/auth/setup/options", {"code": code, "name": "admin"})
check(post(c, "/api/auth/setup/finish", {"credential": admin.create(r.get_json(), uv=False), "recovery_auth": rauth(new_rcode())}).status_code == 400,
      "生体認証・PIN なしのパスキーは登録できない")
r = post(c, "/api/auth/setup/options", {"code": code, "name": "admin"})
check(post(c, "/api/auth/setup/finish", {"credential": admin.create(r.get_json())}).status_code == 400,
      "復旧キーの確認用の値がなければ登録しない")
check(SETUP.exists(), "失敗したらコードは残る")
# 同時に2人：準備は2人とも通っても、管理者になれるのは1人だけ
c2 = app.test_client()
o1 = post(c, "/api/auth/setup/options", {"code": code.lower().replace("-", " "), "name": "admin"}).get_json()
o2 = post(c2, "/api/auth/setup/options", {"code": code, "name": "mallory"}).get_json()
r1 = finish(c, "/api/auth/setup/finish", o1, admin, "admin")
r2 = finish(c2, "/api/auth/setup/finish", o2, SoftAuthenticator(), "mallory")
check(r1.status_code == 200 and r1.get_json()["user"] == {"id": 1, "name": "admin", "admin": True}, "初期設定コードで登録した人が管理者（大文字・区切りは問わない）")
check(r2.status_code == 404, "同時に使っても管理者になれるのは1人だけ")
check(re.fullmatch(r"[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}", r1.get_json()["user_id"]), "ユーザーID（英数字12文字）が自動で付く")
check(not SETUP.exists(), "登録が済んだら初期設定コードのファイルは消える")
check(post(app.test_client(), "/api/auth/setup/options", {"code": code, "name": "x2"}).status_code == 404, "初期設定の窓口は閉じる")
make_app(DATA)
check(not SETUP.exists(), "起動し直しても初期設定コードは作られない")
check(state(c)["loggedIn"] and state(c)["register"], "登録したらそのままログイン状態・新規登録が開く")
check(c.get("/").status_code == 200 and "ログイン完了！！" in c.get("/").get_data(as_text=True), "ログイン後は「ログイン完了！！」")
check(c.get("/admin").status_code == 200, "管理者は管理画面を開ける")

# ---------------------------------------------------------------- 新規登録（一般のアカウント）
alice = SoftAuthenticator()
ca = app.test_client()
r = register(ca, alice, "alice")
check(register(app.test_client(), SoftAuthenticator(), "").status_code == 400, "（空の名前は断る）")
check(r.status_code == 200 and r.get_json()["user"]["admin"] is False, "だれでも名前で新規登録できる（一般のアカウント）")
check(ca.get("/api/hello").get_json()["name"] == "alice", "アプリの API で本人が分かる")
check(ca.get("/admin").status_code == 404, "一般のアカウントには管理画面がない（ある・ないを見せない）")
check(ca.get("/api/admin/users").status_code == 404, "一般のアカウントは管理者の API を使えない")
bob = SoftAuthenticator()
cb = app.test_client()
check(register(cb, bob, "bob").status_code == 200, "（もう1人）")
check(register(app.test_client(), SoftAuthenticator(), "キャロル（テスト）").status_code == 200, "ユーザー名は自由（日本語・記号も可）")
check(register(app.test_client(), SoftAuthenticator(), "dave").status_code == 429, "同じネットワークから1時間に3件まで")

# ---------------------------------------------------------------- アカウントの分離
check(len(ca.get("/api/passkeys").get_json()["items"]) == 1, "自分のパスキーだけが見える")
bob_pk = cb.get("/api/passkeys").get_json()["items"][0]["id"]
check(post(ca, "/api/passkeys/rename", {"id": bob_pk, "name": "x"}).status_code == 404, "他人のパスキーの名前は変えられない")
check(post(ca, "/api/passkeys/delete", {"id": bob_pk}).status_code in (400, 404), "他人のパスキーは消せない")
cl = app.test_client()
r = login(cl, bob)
check(r.status_code == 200 and r.get_json()["user"]["name"] == "bob", "パスキーでログインすると、その持ち主になる（名前の入力なし）")
opts = post(ca, "/api/auth/passkey/options").get_json()
check([c_["id"] for c_ in opts["allowCredentials"]] == [ca.get("/api/passkeys").get_json()["items"][0]["id"]], "本人確認は自分のパスキーだけを出す")
check(post(ca, "/api/auth/passkey/verify", {"credential": bob.get(opts, cid=next(iter(bob.creds)))}).status_code == 401,
      "ログイン中に他人のパスキーで確かめても通らない（なりかわれない）")
check(ca.get("/api/hello").get_json()["name"] == "alice", "失敗しても自分のまま")

# ---------------------------------------------------------------- ログインの守り
c3 = app.test_client()
opts = post(c3, "/api/auth/passkey/options").get_json()
cred = alice.get(opts)
check(post(c3, "/api/auth/passkey/verify", {"credential": cred}).status_code == 200, "（ログイン）")
post(c3, "/api/auth/logout")
check(not state(c3)["loggedIn"], "ログアウトできる")
check(post(c3, "/api/auth/passkey/verify", {"credential": cred}).status_code == 400, "同じ答えの送り直しは通らない")
c4 = app.test_client()
opts = post(c4, "/api/auth/passkey/options").get_json()
check(post(c4, "/api/auth/passkey/verify", {"credential": alice.get(opts, origin="https://evil.example")}).status_code == 401, "別のサイトで作った答えは通らない")
opts = post(c4, "/api/auth/passkey/options").get_json()
check(post(c4, "/api/auth/passkey/verify", {"credential": alice.get(opts, handle=b"x" * 32)}).status_code == 401, "持ち主の違う userHandle は通らない")
with c3.session_transaction() as s:
    s["sid"] = "a" * 43
check(not state(c3)["loggedIn"], "作り話の割符ではログインにならない")
clear_fails(db)

# ---------------------------------------------------------------- 自分のパスキー
check(post(ca, "/api/passkeys/delete", {"id": ca.get("/api/passkeys").get_json()["items"][0]["id"]}).status_code == 400, "最後の1本は消せない")
old_check(ca)
r = post(ca, "/api/passkeys/options")
check(r.status_code == 403 and r.get_json()["reauth"], "時間が経つと、足す前に本人確認が要る")
login(ca, alice)
opts = post(ca, "/api/passkeys/options").get_json()
check(len(opts["excludeCredentials"]) == 1, "自分の登録済みのパスキーは二重に登録させない")
alice2 = SoftAuthenticator()
check(post(ca, "/api/passkeys/finish", {"credential": alice2.create(opts)}).status_code == 200, "パスキーを足せる")
cx = app.test_client()
check(login(cx, alice2).get_json()["user"]["name"] == "alice", "足したパスキーでも同じアカウントに入る")
items = ca.get("/api/passkeys").get_json()["items"]
check(post(ca, "/api/passkeys/rename", {"id": items[1]["id"], "name": "スマホ"}).status_code == 200, "名前を変えられる")
r = post(ca, "/api/passkeys/delete", {"id": items[1]["id"]})
check(r.status_code == 200 and not r.get_json()["own"], "パスキーを消せる")
check(not state(cx)["loggedIn"], "消したパスキーでログインしていた端末はログアウトになる")
check(login(app.test_client(), alice2).status_code == 401, "消したパスキーではログインできない")
al_ev = [r[0] for r in db.execute("SELECT event FROM auth_log WHERE user_id=(SELECT id FROM users WHERE name='alice')")]
check("passkey:add" in al_ev and "passkey:delete" in al_ev, "パスキーの追加と1本ずつの削除も、本人の記録に残る")
clear_fails(db)

# ---------------------------------------------------------------- 管理者
users = c.get("/api/admin/users").get_json()["users"]
check([u["name"] for u in users] == ["admin", "alice", "bob", "キャロル（テスト）"], "管理者は利用者の一覧を見られる")
alice_id, bob_id = users[1]["id"], users[2]["id"]
check(post(c, "/api/admin/users/status", {"id": 1, "banned": True}).status_code == 400, "管理者は止められない")
check(post(c, "/api/admin/users/delete", {"id": 1}).status_code == 400, "管理者は消せない")
check(post(c, "/api/admin/users/status", {"id": "2", "banned": True}).status_code == 404, "番号でない値は断る")
old_check(c)
check(post(c, "/api/admin/users/status", {"id": alice_id, "banned": True}).status_code == 403, "管理者の操作も、前に本人確認が要る")
login(c, admin)
check(post(c, "/api/admin/users/status", {"id": alice_id, "banned": True}).status_code == 200, "利用停止にできる")
check(not state(ca)["loggedIn"], "止めた人のログインはすぐ切れる")
r = login(app.test_client(), alice)
check(r.status_code == 403 and "利用停止" in r.get_json()["error"], "止めた人はログインできない")
check(post(c, "/api/admin/users/status", {"id": alice_id, "banned": False}).status_code == 200, "利用を再開できる")
check(login(app.test_client(), alice).status_code == 200, "再開したらログインできる")
check(post(c, "/api/admin/users/delete", {"id": bob_id}).status_code == 200, "利用者を消せる")
check(not state(cl)["loggedIn"] and not state(cb)["loggedIn"], "消された人のログインは切れる")
check(login(app.test_client(), bob).status_code == 401, "消された人のパスキーは使えない")
check(db.execute("SELECT COUNT(*) FROM passkeys WHERE user_id=?", (bob_id,)).fetchone()[0] == 0, "消した人のパスキーも DB から消える")
clear_fails(db)

# ---------------------------------------------------------------- アカウント・ログインを保つ期間
ca = app.test_client()
login(ca, alice)
a = ca.get("/api/account").get_json()
check(a["name"] == "alice" and a["user_id"] == CODES["alice"][0] and a["session_days"] == 1 and a["session_choices"] == [0, 1, 7, 30],
      "アカウント：ユーザー名・ユーザーID・ログインを保つ期間（既定1日）")
check(db.execute("SELECT COUNT(*) FROM users WHERE uid_enc LIKE ?", ("%" + CODES["alice"][0].replace("-", "") + "%",)).fetchone()[0] == 0,
      "ユーザーIDの平文は DB に残らない")
check(post(ca, "/api/account/session", {"days": 7}).status_code == 200, "（直前に確かめていれば延ばせる）")
old_check(ca)
r = post(ca, "/api/account/session", {"days": 1})
check(r.status_code == 200 and "Expires" in r.headers.get("Set-Cookie", ""), "短くするのは確かめなしでよい（クッキーの期限も合わせる）")
r = post(ca, "/api/account/session", {"days": 30})
check(r.status_code == 403 and r.get_json()["reauth"], "延ばすときはパスキーで確かめる")
login(ca, alice)
check(post(ca, "/api/account/session", {"days": 30}).status_code == 200, "確かめたら延ばせる")
check(post(ca, "/api/account/session", {"days": 5}).status_code == 400, "選べる期間だけ")
check(post(ca, "/api/account/session", {"days": 7.0}).status_code == 400, "日数は整数だけ（7.0 は断る）")
db.execute("UPDATE sessions SET last_seen=last_seen-120 WHERE user_id=?", (alice_id,))
db.commit()
seen = lambda: db.execute("SELECT MAX(last_seen) FROM sessions WHERE user_id=?", (alice_id,)).fetchone()[0]  # noqa: E731
before = seen()
check(post(ca, "/api/noop").status_code == 200 and seen() == before, "書く要求の途中では確定しない（延長はその要求の確定にまとめる）")
check(ca.get("/api/hello").status_code == 200 and seen() > before, "読む要求では、使った時刻を書き換えて延ばす")
r = post(ca, "/api/account/session", {"days": 0})
check(r.status_code == 200 and "Expires" not in r.headers.get("Set-Cookie", "x"), "「毎回」はブラウザーを閉じると消えるクッキー")
db.execute("UPDATE sessions SET last_seen=last_seen-2*86400 WHERE user_id=?", (alice_id,))
db.commit()
check(not state(ca)["loggedIn"], "「毎回」でも、使わないまま1日で切れる")
login(ca, alice)
check(post(ca, "/api/account/session", {"days": 7}).status_code == 200, "（7日に戻す）")
db.execute("UPDATE sessions SET last_seen=last_seen-8*86400 WHERE user_id=?", (alice_id,))
db.commit()
check(not state(ca)["loggedIn"], "選んだ期間より長く使わなければ切れる")
login(ca, alice)
db.execute("UPDATE sessions SET created=created-91*86400 WHERE user_id=?", (alice_id,))
db.commit()
check(not state(ca)["loggedIn"], "使い続けていても90日で再ログイン")
login(ca, alice)

# ---------------------------------------------------------------- 復旧（ユーザーID＋復旧キー）
uid_a, rc_a = CODES["alice"]
cr = app.test_client()
check(post(cr, "/api/auth/recover", {"user_id": uid_a, "auth": rauth(rc_a)}).status_code == 400, "作業証明がなければ受け付けない")
check(post(cr, "/api/auth/recover", {"user_id": uid_a, "auth": rauth(new_rcode()), **solve_pow(cr)}).status_code == 401, "違う復旧キーは通らない")
pw = solve_pow(cr)
r = post(cr, "/api/auth/recover", {"user_id": uid_a.lower().replace("-", ""), "auth": rauth(rc_a.lower()), **pw})
check(r.status_code == 200 and r.get_json()["name"] == "alice", "ユーザーID＋復旧キーで復旧モードに入れる（大文字・区切りは問わない）")
check(post(app.test_client(), "/api/auth/recover", {"user_id": uid_a, "auth": rauth(rc_a), **pw}).status_code == 400, "同じ作業証明は使い回せない")
st = state(cr)
check(st["recovery"] and not st["loggedIn"], "復旧モードはログインではない")
check(cr.get("/api/hello").status_code == 401 and cr.get("/api/passkeys").status_code == 401 and cr.get("/api/account").status_code == 401,
      "復旧モードでは、アプリもアカウントの操作も使えない")
opts = post(cr, "/api/recovery/passkey/options").get_json()
check(len(opts["excludeCredentials"]) == 1, "復旧のパスキーも、本人の登録済みのものは二重に登録させない")
alice3 = SoftAuthenticator()
r = post(cr, "/api/recovery/passkey/finish", {"credential": SoftAuthenticator().create(opts)})
check(r.status_code == 400, "新しい復旧キーがなければ登録しない")
opts = post(cr, "/api/recovery/passkey/options").get_json()
rc_new = new_rcode()
r = post(cr, "/api/recovery/passkey/finish", {"credential": alice3.create(opts), "recovery_auth": rauth(rc_new)})
check(r.status_code == 200 and r.get_json()["user_id"] == uid_a and state(cr)["loggedIn"], "新しいパスキーを作るとログインできる（ユーザーIDは同じ）")
check(not state(ca)["loggedIn"], "復旧したら、ほかの端末はすべてログアウト")
check(login(app.test_client(), alice3).status_code == 200, "新しいパスキーでログインできる")
check(post(app.test_client(), "/api/auth/recover", {"user_id": uid_a, "auth": rauth(rc_a), **solve_pow(cr)}).status_code == 401, "使った復旧キーはもう使えない")
cr2 = app.test_client()
check(post(cr2, "/api/auth/recover", {"user_id": uid_a, "auth": rauth(rc_new), **solve_pow(cr2)}).status_code == 200, "新しい復旧キーで入れる")
with cr2.session_transaction():
    pass
db.execute("UPDATE sessions SET created=created-901 WHERE scope='recovery'")
db.commit()
check(post(cr2, "/api/recovery/passkey/options").status_code == 401 and not state(cr2)["recovery"], "復旧モードは15分で切れる")
db.execute("DELETE FROM auth_log WHERE event LIKE 'fail:recover%'")
db.commit()
res = [post(app.test_client(), "/api/auth/recover", {"user_id": uid_a, "auth": rauth(new_rcode()), **solve_pow(cr)}).status_code for _ in range(5)]
check(res == [401] * 5, "（同じネットワークから15分に5回まで）")
check(post(app.test_client(), "/api/auth/recover", {"user_id": uid_a, "auth": rauth(rc_new), **solve_pow(cr)}).status_code == 429, "失敗が続くと、正しい復旧キーでも待たせる")
db.execute("DELETE FROM auth_log WHERE event='fail:recover'")  # ネットワークの分だけ消す（ID の分は残す）
db.commit()
check(post(app.test_client(), "/api/auth/recover", {"user_id": uid_a, "auth": rauth(rc_new), **solve_pow(cr)}).status_code == 429, "同じユーザーIDへの失敗が続くと、そのIDの復旧を止める")
db.execute("DELETE FROM auth_log WHERE event LIKE 'fail:recover%'")
db.commit()
easy = solve_pow(cr)  # 攻撃が増える前に取った、易しい問題
db.executemany("INSERT INTO auth_log(at,event,net) VALUES(strftime('%s','now'),'fail:recover',?)", [(f"10.9.{i}.0/24",) for i in range(50)])
db.commit()
r = post(app.test_client(), "/api/auth/recover", {"user_id": uid_a, "auth": rauth(new_rcode()), **easy})
check(r.status_code == 400 and r.get_json().get("pow"), "難しくなったあとは、前に取った易しい問題では通らない")
check(cr.get("/api/auth/pow").get_json()["bits"] == 19, "（失敗が1時間に50回で、+3ビット）")
db.execute("DELETE FROM auth_log WHERE event LIKE 'fail:recover%'")
db.commit()

# 復旧キーを作り直す
cn = app.test_client()
login(cn, alice3)
old_check(cn)
rc3 = new_rcode()
check(post(cn, "/api/account/recovery", {"auth": rauth(rc3)}).status_code == 403, "作り直す前に、パスキーで確かめる")
login(cn, alice3)
check(post(cn, "/api/account/recovery", {"auth": "xyz"}).status_code == 400, "確認用の値の形が違えば断る")
check(post(cn, "/api/account/recovery", {"auth": rauth(rc3)}).get_json()["user_id"] == uid_a, "復旧キーを作り直せる")
check(post(app.test_client(), "/api/auth/recover", {"user_id": uid_a, "auth": rauth(rc_new), **solve_pow(cr)}).status_code == 401, "前の復旧キーは使えなくなる")
check(post(app.test_client(), "/api/auth/recover", {"user_id": uid_a, "auth": rauth(rc3), **solve_pow(cr)}).status_code == 200, "新しい復旧キーが使える")
db.execute("UPDATE users SET banned=1 WHERE id=?", (alice_id,))
db.commit()
check(post(app.test_client(), "/api/auth/recover", {"user_id": uid_a, "auth": rauth(rc3), **solve_pow(cr)}).status_code == 403, "利用停止の人は復旧できない")
db.execute("UPDATE users SET banned=0 WHERE id=?", (alice_id,))
db.execute("DELETE FROM auth_log WHERE event LIKE 'fail%'")
db.commit()
users = c.get("/api/admin/users").get_json()["users"]
check(users[1]["user_id"] == uid_a and "uid_enc" not in users[1], "管理画面にユーザーIDが出る（暗号化した値は出さない）")

# ---------------------------------------------------------------- ユーザー名の変更・端末・セキュリティキー・退会
db.execute("DELETE FROM auth_log WHERE event='register'")
db.commit()
dan = SoftAuthenticator()
cd1 = app.test_client()
check(register(cd1, dan, "dan").status_code == 200, "（試す人）")
dan_id = cd1.get("/api/hello").get_json()["id"]
check(post(cd1, "/api/account/name", {"name": "  だん　さん "}).get_json()["name"] == "だん さん", "ユーザー名はあとから変えられる（空白はまとめる）")
check(post(cd1, "/api/account/name", {"name": ""}).status_code == 400 and post(cd1, "/api/account/name", {"name": "x" * 21}).status_code == 400,
      "変えるときも、空や長すぎる名前は断る")
check(cd1.get("/api/account").get_json()["user_id"] == CODES["dan"][0], "名前を変えてもユーザーIDは同じ")

cd2, cd3 = app.test_client(), app.test_client()
login(cd2, dan)
login(cd3, dan)
items = cd1.get("/api/account/devices").get_json()["items"]
check(len(items) == 3 and sum(1 for x in items if x["current"]) == 1 and "sid" not in str(items), "ログイン中の端末の一覧（この端末に印・割符の鍵は出さない）")
other = next(x for x in items if not x["current"])
check(post(cd2, "/api/account/devices/logout", {"id": other["id"]}).status_code in (200, 403), "（1台だけログアウト）")
r = post(cd1, "/api/account/devices/logout", {"id": "x" * 64})
check(r.status_code == 404, "ない端末は断る")
old_check(cd1)
check(post(cd1, "/api/account/logout-others").status_code == 403, "ほかの端末のログアウトは、前にパスキーで確かめる")
login(cd1, dan)
check(post(cd1, "/api/account/logout-others").get_json()["count"] >= 1, "この端末以外をすべてログアウトできる")
check(state(cd1)["loggedIn"] and not state(cd2)["loggedIn"] and not state(cd3)["loggedIn"], "この端末はそのまま・ほかはログアウト")
login(cd2, dan)
sid2 = next(x["id"] for x in cd1.get("/api/account/devices").get_json()["items"] if not x["current"])
check(post(cd1, "/api/account/devices/logout", {"id": sid2}).get_json()["own"] is False and not state(cd2)["loggedIn"], "1台だけログアウトできる")
cx = app.test_client()
login(cx, dan)
check(cx.get("/api/account/devices").status_code == 200 and all(x["id"] != "" for x in cx.get("/api/account/devices").get_json()["items"]), "（もう1台）")
other_c = app.test_client()
login(other_c, alice3)
check(post(other_c, "/api/account/devices/logout", {"id": next(x["id"] for x in cx.get("/api/account/devices").get_json()["items"] if x["current"])}).status_code == 404,
      "他人の端末はログアウトさせられない")

# 物理のセキュリティキー：2本必須
key1, key2, key3 = SoftAuthenticator(), SoftAuthenticator(), SoftAuthenticator()
opts = post(cd1, "/api/passkeys/options", {"hint": "security-key"}).get_json()
check(opts.get("hints") == ["security-key"], "セキュリティキーを足すときは、端末にその種類を伝える")
r = post(cd1, "/api/passkeys/finish", {"credential": key1.create(opts, sk=True)})
check(r.status_code == 200 and r.get_json()["pending"], "1本目のセキュリティキーは保留になる")
check(login(app.test_client(), key1).status_code == 401, "保留のセキュリティキーではログインできない")
opts = post(cd1, "/api/auth/passkey/options").get_json()
check(len(opts["allowCredentials"]) == 1, "保留のキーは本人確認の候補にも出さない")
opts = post(cd1, "/api/passkeys/options", {"hint": "security-key"}).get_json()
r = post(cd1, "/api/passkeys/finish", {"credential": key2.create(opts, sk=True)})
check(r.status_code == 200 and r.get_json()["activated"], "2本目を登録すると、2本とも使えるようになる")
check(login(app.test_client(), key1).status_code == 200 and login(app.test_client(), key2).status_code == 200, "2本ともログインに使える")
pk_items = cd1.get("/api/passkeys").get_json()["items"]
k1 = next(x for x in pk_items if x["kind"] == "security-key")
r = post(cd1, "/api/passkeys/delete", {"id": k1["id"]})
check(r.status_code == 400 and r.get_json()["sk_pair"], "2本のうち1本だけは消せない（2本必須）")
opts = post(cd1, "/api/passkeys/options", {"hint": "security-key"}).get_json()
check(post(cd1, "/api/passkeys/finish", {"credential": key3.create(opts, sk=True)}).get_json().get("pending") is None, "3本目はすぐ使える")
check(post(cd1, "/api/passkeys/delete", {"id": k1["id"]}).status_code == 200, "3本あれば1本は消せる")
check(post(cd1, "/api/passkeys/delete-security-keys").get_json()["count"] == 2, "セキュリティキーをまとめて消せる")
check(login(app.test_client(), key2).status_code == 401, "消したセキュリティキーは使えない")
clear_fails(db)
ck = app.test_client()
check(register(ck, SoftAuthenticator(), "keyonly", sk=True).status_code == 200, "登録のときはセキュリティキー1本でもよい（ないとログインできないため）")
r = post(ck, "/api/passkeys/delete-security-keys")
check(r.status_code == 400, "ほかのパスキーがなければ、まとめて消すことはできない")
opts = post(cd1, "/api/passkeys/options", {"hint": "security-key"}).get_json()
post(cd1, "/api/passkeys/finish", {"credential": SoftAuthenticator().create(opts, sk=True)})
pend = next(x for x in cd1.get("/api/passkeys").get_json()["items"] if x["pending"])
check(post(cd1, "/api/passkeys/delete", {"id": pend["id"]}).status_code == 200, "保留のキーはいつでも消せる")

# 退会
check(post(c, "/api/account/withdraw", {"confirm": "withdraw"}).status_code == 400, "管理者は退会できない")
check(post(cd1, "/api/account/withdraw", {"confirm": "x"}).status_code == 400, "確認がなければ退会しない")
login(cd2, dan)
old_check(cd1)
check(post(cd1, "/api/account/withdraw", {"confirm": "withdraw"}).status_code == 403, "退会の前にパスキーで確かめる")
login(cd1, dan)
r = post(cd1, "/api/account/withdraw", {"confirm": "withdraw"})
check(r.status_code == 200 and r.get_json()["days"] == 30, "退会の手続き（30日後に完全に削除）")
check(not state(cd1)["loggedIn"] and not state(cd2)["loggedIn"], "退会したら、すべての端末でログアウト")
users = c.get("/api/admin/users").get_json()["users"]
check(next(u for u in users if u["id"] == dan_id)["delete_after"], "管理画面で退会の手続き中が分かる")
r = login(app.test_client(), dan)
check(r.status_code == 200 and r.get_json()["withdraw_cancelled"], "期限までにパスキーでログインすると、退会は取り消される")
check(db.execute("SELECT delete_after FROM users WHERE id=?", (dan_id,)).fetchone()[0] is None, "（取り消し済み）")
cw = app.test_client()
login(cw, dan)
post(cw, "/api/account/withdraw", {"confirm": "withdraw"})
db.execute("UPDATE users SET delete_after='2000-01-01T00:00:00' WHERE id=?", (dan_id,))
db.commit()
make_app(DATA)  # 起動時の掃除
check(db.execute("SELECT COUNT(*) FROM users WHERE id=?", (dan_id,)).fetchone()[0] == 0
      and db.execute("SELECT COUNT(*) FROM passkeys WHERE user_id=?", (dan_id,)).fetchone()[0] == 0,
      "期限を過ぎたら、アカウントとパスキーを完全に消す")
check(login(app.test_client(), dan).status_code == 401, "消えた人のパスキーは使えない")
db.execute("INSERT INTO auth_log(at,event,net) VALUES(?,?,?)", (1, "old", "x"))
db.execute("INSERT INTO auth_log(at,event,net) VALUES(strftime('%s','now')-399*86400,'keep','x')")
db.commit()
gate = app.extensions["pkvault2"]
gate._last_purge = 0
app.test_client().get("/api/auth/state")  # 1時間ごとの掃除を今すぐ走らせる
check(db.execute("SELECT COUNT(*) FROM auth_log WHERE event='old'").fetchone()[0] == 0
      and db.execute("SELECT COUNT(*) FROM auth_log WHERE event='keep'").fetchone()[0] == 1,
      "認証ログは400日より古いものを、動かしたままでも消す（400日以内は残す）")
db.execute("DELETE FROM auth_log WHERE event='register'")
db.commit()
last = register(app.test_client(), SoftAuthenticator(), "last-one").get_json()["user"]["id"]
check(last == db.execute("SELECT MAX(id) FROM users").fetchone()[0], "（いちばん新しい人）")
login(c, admin)
check(post(c, "/api/admin/users/delete", {"id": last}).status_code == 200, "（いちばん新しい人を消す）")
r = register(app.test_client(), SoftAuthenticator(), "next-one")
check(r.status_code == 200 and r.get_json()["user"]["id"] > last, "消した人の番号は、次の人に使い回さない")
clear_fails(db)

# ---------------------------------------------------------------- 回数制限・期限
c5 = app.test_client()
res = []
for _ in range(11):
    opts = post(c5, "/api/auth/passkey/options").get_json()
    res.append(post(c5, "/api/auth/passkey/verify", {"credential": SoftAuthenticator().create(
        {"rp": {"id": "localhost"}, "user": {"id": b64(b"z")}, "challenge": opts["challenge"]})}).status_code)
check(res[:10] == [401] * 10 and res[10] == 429, "失敗が続くと待たされる")
clear_fails(db)
db.execute("UPDATE sessions SET last_seen=0")
db.commit()
check(not state(c)["loggedIn"], "長く使わなければ切れる")

# ---------------------------------------------------------------- ヘッダー・本番の設定
r = c.get("/login")
check("frame-ancestors 'none'" in r.headers.get("Content-Security-Policy", "") and r.headers.get("Cache-Control") == "no-store", "画面に CSP を付け、控えを残させない")
check(c.get("/api/auth/state").headers.get("Cache-Control") == "no-store", "API は控えを残させない")
check(app.test_client().get("/api/auth/state", base_url="http://192.168.0.5").get_json()["available"] is False, "IP アドレスではパスキーを使えないと知らせる")
appp = make_app(os.path.join(TMP, "prod"), rp_id="app.example.com")
cp = appp.test_client()
check(cp.get("/login", base_url="https://evil.example").status_code == 404, "決めたドメイン以外の名前では開かない")
check(cp.get("/api/auth/state", base_url="https://app.example.com").get_json()["available"], "決めたドメインではパスキーが使える")
check(cp.get("/api/auth/state", base_url="http://localhost").get_json()["available"] is False, "ドメインを決めたら localhost では初期設定させない")
r = cp.post("/api/auth/passkey/options", json={}, base_url="https://app.example.com")
check("Secure" in r.headers.get("Set-Cookie", "") and "HttpOnly" in r.headers.get("Set-Cookie", ""), "本番のクッキーは Secure・HttpOnly")

# ---------------------------------------------------------------- ログインの記録（本人）・気をつけたい記録（管理者）
db.execute("DELETE FROM auth_log WHERE event LIKE 'fail%' OR event='register'")
db.commit()
eve, mal = SoftAuthenticator(), SoftAuthenticator()
ce = app.test_client()
check(register(ce, eve, "eve").status_code == 200, "（記録の試し：本人）")
cm = app.test_client()
check(register(cm, mal, "mallory").status_code == 200, "（記録の試し：ほかの人）")
uid_e, rc_e = CODES["eve"]
login(app.test_client(), eve)
cx2 = app.test_client()
check(post(cx2, "/api/auth/recover", {"user_id": uid_e, "auth": rauth(new_rcode()), **solve_pow(cx2)}).status_code == 401, "（だれかが eve の復旧を試して失敗）")
r = ce.get("/api/account/log", headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0) Chrome/130.0"})
items = r.get_json()["items"]
events = [x["event"] for x in items]
check(r.status_code == 200 and "register" in events and events.count("login") >= 1, "本人は自分のログインの記録を見られる")
check("recovery:failed" in events, "本人のユーザーIDへの復旧の失敗（だれかが試した）も、本人の記録に出る")
failed = next(x for x in items if x["event"] == "recovery:failed")
check(failed["net"] == "" and failed["device"] == "", "失敗の記録には、試した側の接続元や端末を出さない")
check(all(x["net"] for x in items if x["event"] != "recovery:failed"), "本人の操作の記録には、接続元が出る")
check(r.get_json()["keep_days"] == 400, "記録を残す日数（400日）も返す")
m_events = [x["event"] for x in cm.get("/api/account/log").get_json()["items"]]
check("recovery:failed" not in m_events, "ほかの人の記録（eve への復旧の失敗）は見えない")
check(app.test_client().get("/api/account/log").status_code == 401, "ログインしていなければ記録は見えない")
ce_ua = app.test_client()
login(ce_ua, eve)
ce_ua.post("/api/auth/logout", json={}, headers={"User-Agent": "Mozilla/5.0 (iPhone) Safari/605.1"})
rows = db.execute("SELECT ua FROM auth_log WHERE user_id=(SELECT id FROM users WHERE name='eve') AND ua<>''").fetchall()
check(len(rows) >= 1, "記録にブラウザーの名乗りを残す")
check(cm.get("/api/admin/log").status_code == 404, "一般のアカウントは管理者の記録を見られない")
admin_cid = unb64(db.execute("SELECT id FROM passkeys WHERE user_id=1 ORDER BY created LIMIT 1").fetchone()[0])
check(login(c, admin, cid=admin_cid).status_code == 200, "（管理者でログイン）")
r = c.get("/api/admin/log")
d = r.get_json()
check(r.status_code == 200 and any(x["event"] == "fail:recover" for x in d["items"]) and d["last24h"]["fail:recover"] >= 1,
      "管理者は、復旧の失敗などの気をつけたい記録と、24時間の失敗の数を見られる")
check(all(not (x["net"] or "").startswith("uid:") for x in d["items"]), "管理者の記録にも、ユーザーIDの照合用の値は出さない")
check(not any(x["event"] == "fail:recover:id" for x in d["items"]), "管理者の記録で、復旧の失敗1回を2行に出さない")
check(not any(x["event"] in ("login", "register", "recovery:done") for x in d["items"]), "全体の記録には、利用者に結びつく記録を出さない（1人ずつ見る）")
eve_id = db.execute("SELECT id FROM users WHERE name='eve'").fetchone()[0]
r = c.get(f"/api/admin/users/{eve_id}/log")
ev = [x["event"] for x in r.get_json()["items"]]
check(r.status_code == 200 and "register" in ev and "login" in ev and "recovery:failed" in ev, "管理者は、1人ずつのログインの記録を見られる")
fx = next(x for x in r.get_json()["items"] if x["event"] == "recovery:failed")
check(fx["net"] == "" and fx["device"] == "", "1人ずつの記録でも、復旧を試した側の接続元・端末は出さない")
check(cm.get(f"/api/admin/users/{eve_id}/log").status_code == 404, "一般のアカウントは、ほかの人の記録を見られない")
check(c.get("/api/admin/users/999999/log").status_code == 404, "いない利用者の記録は 404")
check(post(c, "/api/admin/users/status", {"id": eve_id, "banned": True}).status_code == 200, "（eve を利用停止）")
check(post(c, "/api/admin/users/status", {"id": eve_id, "banned": False}).status_code == 200, "（eve を再開）")
ev = [x["event"] for x in c.get(f"/api/admin/users/{eve_id}/log").get_json()["items"]]
check("admin:ban" in ev and "admin:unban" in ev, "利用停止と再開は、された人の記録に残る")
adm = [x for x in c.get(f"/api/admin/users/{eve_id}/log").get_json()["items"] if x["event"].startswith("admin:")]
check(all(x["net"] == "" and x["device"] == "" for x in adm), "管理者の操作の行には、管理者の接続元・端末を出さない")
check(login(ce, eve).status_code == 200, "（再開したので eve はまたログインできる）")
ce_ev = [x["event"] for x in ce.get("/api/account/log").get_json()["items"]]
check("admin:ban" not in ce_ev, "本人の記録には、管理者の操作は出さない")

# 前の版の DB（記録にブラウザーの名乗りの欄がない）も、起動すると欄が足される
OLD = os.path.join(TMP, "old-db")
os.makedirs(OLD)
o = sqlite3.connect(os.path.join(OLD, "pkvault2.db"))
o.execute("CREATE TABLE auth_log(id INTEGER PRIMARY KEY, at INTEGER NOT NULL, event TEXT NOT NULL, user_id INTEGER, net TEXT NOT NULL DEFAULT '')")
o.execute("INSERT INTO auth_log(at,event,net) VALUES(strftime('%s','now'),'login','1.2.3.4')")
o.commit()
o.close()
make_app(OLD)
o = sqlite3.connect(os.path.join(OLD, "pkvault2.db"))
cols = [r[1] for r in o.execute("PRAGMA table_info(auth_log)")]
check("ua" in cols and o.execute("SELECT COUNT(*) FROM auth_log WHERE event='login'").fetchone()[0] == 1,
      "前の版の DB には、記録をそのまま残して欄だけを足す")
o.close()

# secret.key を作り直したとき（漏れたかもしれないときの対処）
RD = os.path.join(TMP, "rotate")
appr = make_app(RD)
cr1 = appr.test_client()
radmin, rbob = SoftAuthenticator(), SoftAuthenticator()
check(setup(cr1, radmin, (Path(RD) / "setup-code.txt").read_text().strip(), "radmin").status_code == 200, "（作り直しの試し：管理者）")
crb = appr.test_client()
check(register(crb, rbob, "rbob").status_code == 200, "（作り直しの試し：一般）")
old_uid, old_rc = CODES["rbob"]
os.remove(os.path.join(RD, "secret.key"))
appr2 = make_app(RD)  # 新しい secret.key で起動し直す
old_cookie = crb.get_cookie("pkv_session").value
c_old = appr2.test_client()
c_old.set_cookie("pkv_session", old_cookie)
check(not state(c_old)["loggedIn"], "secret.key を作り直すと、前のクッキーは使えない（全員がログアウトする）")
c_new = appr2.test_client()
check(login(c_new, rbob).status_code == 200, "パスキーはそのまま使える（サーバーには公開鍵しかない）")
a = c_new.get("/api/account")
check(a.status_code == 200 and a.get_json()["user_id"] and a.get_json()["user_id"] != old_uid and a.get_json()["recovery_created"] is None,
      "読めなくなったユーザーIDは付け直し、使えない復旧キーは消す（アカウント画面がエラーにならない）")
new_uid = a.get_json()["user_id"]
check(c_new.get("/api/account").get_json()["user_id"] == new_uid, "付け直したユーザーIDは次からも同じ")
ca2 = appr2.test_client()
login(ca2, radmin)
r = ca2.get("/api/admin/users")
check(r.status_code == 200 and all(u["user_id"] for u in r.get_json()["users"]), "管理画面もエラーにならない（読めないユーザーIDは付け直す）")
check(post(appr2.test_client(), "/api/auth/recover", {"user_id": old_uid, "auth": rauth(old_rc), **solve_pow(appr2.test_client())}).status_code == 401,
      "前の鍵で作った復旧キーは使えない")
rc_rot = new_rcode()
check(post(c_new, "/api/account/recovery", {"auth": rauth(rc_rot)}).get_json()["user_id"] == new_uid, "復旧キーを作り直せる")
crr = appr2.test_client()
check(post(crr, "/api/auth/recover", {"user_id": new_uid, "auth": rauth(rc_rot), **solve_pow(crr)}).status_code == 200,
      "新しいユーザーIDと、作り直した復旧キーで復旧できる")

check(sqlite3.connect(os.path.join(RD, "pkvault2.db")).execute("SELECT COUNT(*) FROM auth_log WHERE event='secret:changed'").fetchone()[0] == 1,
      "secret.key が入れ替わったことを認証ログに残す")

# 初期設定の前に secret.key を作り直しても、初期設定できる
PD = os.path.join(TMP, "rotate-before-setup")
make_app(PD)
code_before = (Path(PD) / "setup-code.txt").read_text().strip()
os.remove(os.path.join(PD, "secret.key"))
appq = make_app(PD)
code_after = (Path(PD) / "setup-code.txt").read_text().strip()
check(code_after != code_before, "初期設定の前に secret.key を作り直すと、初期設定コードも作り直す")
check(setup(appq.test_client(), SoftAuthenticator(), code_before, "x").status_code == 401, "前の初期設定コードは使えない")
check(setup(appq.test_client(), SoftAuthenticator(), code_after, "owner").status_code == 200, "新しい初期設定コードで初期設定できる")
make_app(PD)
check(sqlite3.connect(os.path.join(PD, "pkvault2.db")).execute("SELECT COUNT(*) FROM auth_log WHERE event='secret:changed'").fetchone()[0] == 1,
      "鍵が同じなら、起動し直しても入れ替わりとは記録しない")

# 送信の大きさの上限（既定 1MB、アプリが決めた値はそのまま）
big = b"{" + b" " * (2 * 1024 * 1024) + b"}"
appm = make_app(os.path.join(TMP, "maxlen"))
check(appm.config["MAX_CONTENT_LENGTH"] == 1024 * 1024, "送信の上限は既定で 1MB")
check(appm.test_client().post("/api/auth/setup/options", data=big, content_type="application/json").status_code == 413,
      "1MB を超える送信は 413 で断る")
appm2 = Flask(__name__)
appm2.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
PasskeyKit(appm2, Config(app_name="試験", data_dir=os.path.join(TMP, "maxlen2")))
check(appm2.config["MAX_CONTENT_LENGTH"] == 5 * 1024 * 1024, "アプリが先に決めた上限は書き換えない")

# 新規登録を閉じる
appc = make_app(os.path.join(TMP, "closed"), open_registration=False)
cc = appc.test_client()
check(setup(cc, SoftAuthenticator(), (Path(TMP) / "closed" / "setup-code.txt").read_text().strip()).status_code == 200, "（初期設定）")
check(not state(cc)["register"] and post(appc.test_client(), "/api/auth/register/options", {"name": "zed"}).status_code == 404,
      "open_registration=False なら新規登録の窓口はない")

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{passed} passed")
