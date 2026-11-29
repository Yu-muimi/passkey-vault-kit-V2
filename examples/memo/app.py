# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Yu-muimi
# passkey-vault-kit-V2 — https://github.com/Yu-muimi （ライセンスの全文は LICENSE）
"""見本その2：自分だけのメモ帳（部品の上に、自分のアプリを作る見本）

  python examples/memo/app.py      … http://localhost:5300

- ログインの画面・アカウント画面・管理画面は部品のものをそのまま使う
- ログイン後の画面（pages/home.html）と、メモの API と表（memos）だけを、このアプリが持つ
- メモは書いた本人にしか見えない。アカウントが消えると（退会・管理者の削除）、その人のメモも消える
"""
import os
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))  # 部品（pkvault2）をこのリポジトリから読む

from flask import Flask, request, send_from_directory  # noqa: E402

from pkvault2 import Config, PasskeyKit  # noqa: E402

app = Flask(__name__, static_folder=str(HERE / "static"), static_url_path="/static")
kit = PasskeyKit(app, Config(
    app_name="メモ帳",
    data_dir=os.environ.get("MEMO_DATA", HERE / "data"),
    # 公開するときは：rp_id="memo.example.com"、Cloudflare Tunnel の後ろなら client_ip_header="CF-Connecting-IP"
))

# ---- アプリの表：部品と同じ DB に置く。user_id は部品の users の番号（消した人の番号は使い回されない）
conn = kit.connect()
conn.execute("""CREATE TABLE IF NOT EXISTS memos(
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,  -- アカウントが消えたらメモも消える
  text TEXT NOT NULL,
  created TEXT NOT NULL
)""")
conn.commit()
conn.close()


# ---- 画面：ログインしていなければ、部品がログイン画面へ回す
@app.get("/")
def home():
    return send_from_directory(HERE / "pages", "home.html", max_age=0)


# ---- API：@kit.login_required を付けると、ログインした人だけが使える
@app.get("/api/memos")
@kit.login_required
def list_memos():
    me = kit.current_user()["id"]
    rows = kit.db().execute("SELECT id, text, created FROM memos WHERE user_id=? ORDER BY id DESC", (me,)).fetchall()
    return {"memos": [dict(r) for r in rows]}


@app.post("/api/memos")
@kit.login_required
def add_memo():
    me = kit.current_user()["id"]
    text = (request.get_json(silent=True) or {}).get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 1000:
        return {"error": "メモは1〜1000文字で書いてください。"}, 400
    kit.db().execute("INSERT INTO memos(user_id, text, created) VALUES(?,?,?)",
                     (me, text.strip(), datetime.now().isoformat(timespec="seconds")))
    kit.db().commit()  # 書いたら確定する（確定しないと取り消される）
    return {"ok": True}


@app.post("/api/memos/delete")
@kit.login_required
def delete_memo():
    me = kit.current_user()["id"]
    memo_id = (request.get_json(silent=True) or {}).get("id")
    cur = kit.db().execute("DELETE FROM memos WHERE id=? AND user_id=?", (memo_id, me))  # 自分のメモだけ消せる
    kit.db().commit()
    return ({"ok": True}, 200) if cur.rowcount else ({"error": "メモが見つかりません。"}, 404)


if __name__ == "__main__":
    app.run("127.0.0.1", int(os.environ.get("PORT", 5300)), debug=False)
