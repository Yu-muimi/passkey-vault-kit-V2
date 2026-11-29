# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Yu-muimi
# passkey-vault-kit-V2 — https://github.com/Yu-muimi （ライセンスの全文は LICENSE）
"""見本その2（examples/memo）の試験：部品の上に作ったアプリが、ログイン・本人だけのデータ・アカウントの削除と正しくつながるか

  python tests/test_example.py
"""
import os
import runpy
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from softauth import SoftAuthenticator, new_rcode, rauth  # noqa: E402

TMP = tempfile.mkdtemp(prefix="pkvault2-memo-test-")
os.environ["MEMO_DATA"] = TMP
mod = runpy.run_path(str(ROOT / "examples" / "memo" / "app.py"), run_name="memo_test")
app = mod["app"]
passed = 0


def check(cond, label):
    global passed
    if not cond:
        shutil.rmtree(TMP, ignore_errors=True)
        raise SystemExit(f"FAIL: {label}")
    passed += 1
    print("ok -", label)


def post(c, path, data=None):
    return c.post(path, json=data if data is not None else {})


def create(c, auth, options, finish, payload):
    r = post(c, options, payload)
    assert r.status_code == 200, r.get_json()
    return post(c, finish, {"credential": auth.create(r.get_json()), "recovery_auth": rauth(new_rcode())})


# 管理者（初期設定コード）と、一般の2人
code = (Path(TMP) / "setup-code.txt").read_text().strip()
ca, cb, cc = app.test_client(), app.test_client(), app.test_client()
admin, bob, carol = SoftAuthenticator(), SoftAuthenticator(), SoftAuthenticator()
check(create(ca, admin, "/api/auth/setup/options", "/api/auth/setup/finish", {"code": code, "name": "admin"}).status_code == 200, "初期設定で管理者を作れる")
check(create(cb, bob, "/api/auth/register/options", "/api/auth/register/finish", {"name": "bob"}).status_code == 200, "（一般の人1）")
check(create(cc, carol, "/api/auth/register/options", "/api/auth/register/finish", {"name": "carol"}).status_code == 200, "（一般の人2）")

anon = app.test_client()
r = anon.get("/")
check(r.status_code == 302 and r.headers["Location"].startswith("/login"), "ログイン前は、アプリの画面からログイン画面へ回る")
check(anon.get("/api/memos").status_code == 401, "ログイン前は、アプリの API を使えない")
check(post(anon, "/api/memos", {"text": "x"}).status_code == 401, "ログイン前は、メモを書けない")
check(cb.get("/").status_code == 200 and "自分だけのメモ" in cb.get("/").get_data(as_text=True), "ログイン後は、アプリの画面が開く")
check(cb.get("/static/memo.js").status_code == 200 and cb.get("/js/common.js").status_code == 200, "アプリの部品と、部品の画面の部品を読める")

check(post(cb, "/api/memos", {"text": "  bob のメモ  "}).status_code == 200, "メモを書ける")
check(post(cb, "/api/memos", {"text": ""}).status_code == 400 and post(cb, "/api/memos", {"text": "x" * 1001}).status_code == 400, "空や長すぎるメモは断る")
check(post(cc, "/api/memos", {"text": "carol のメモ"}).status_code == 200, "（もう1人も書く）")
mb = cb.get("/api/memos").get_json()["memos"]
mc = cc.get("/api/memos").get_json()["memos"]
check([m["text"] for m in mb] == ["bob のメモ"] and [m["text"] for m in mc] == ["carol のメモ"], "メモは書いた本人にしか見えない")
check(post(cc, "/api/memos/delete", {"id": mb[0]["id"]}).status_code == 404, "他人のメモは消せない")
check(len(cb.get("/api/memos").get_json()["memos"]) == 1, "（消されていない）")
check(app.test_client().post("/api/memos", json={"text": "x"}, headers={"Origin": "https://evil.example"}).status_code == 403,
      "ほかのサイトからの書き込みは、アプリの API でも断る")

# 管理者が carol を消すと、carol のメモも消える
users = ca.get("/api/admin/users").get_json()["users"]
carol_id = next(u["id"] for u in users if u["name"] == "carol")
check(post(ca, "/api/admin/users/delete", {"id": carol_id}).status_code == 200, "（管理者が carol を消す）")
db = sqlite3.connect(os.path.join(TMP, "pkvault2.db"))
check(db.execute("SELECT COUNT(*) FROM memos WHERE user_id=?", (carol_id,)).fetchone()[0] == 0, "アカウントを消すと、その人のメモも消える")
check(post(cb, "/api/memos/delete", {"id": mb[0]["id"]}).status_code == 200 and cb.get("/api/memos").get_json()["memos"] == [], "自分のメモは消せる")
db.close()

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{passed} passed")
