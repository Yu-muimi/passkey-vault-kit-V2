# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Yu-muimi
# passkey-vault-kit-V2 — https://github.com/Yu-muimi （ライセンスの全文は LICENSE）
"""見本：ログインしたら「ログイン完了！！」と出るだけのアプリ（そのまま一通り動く、完全なデモ）

  python app.py      … http://localhost:5200 （パスキーは localhost なら http でも使える）

最初に開くと「はじめての設定」の画面になる。data/setup-code.txt のコードを入れて登録した人が管理者になる。
"""
import os
from pathlib import Path

from flask import Flask

from pkvault2 import Config, PasskeyKit

# ---- 公開するときに書き換えるところ（手元で試すだけなら、このままでよい）
DOMAIN = None               # 独自ドメイン（例 "app.example.com"）。決めると、パスキーはこのドメインでだけ使える
BEHIND_CLOUDFLARE = False   # Cloudflare Tunnel などの中継の後ろに置くなら True（中継がないのに True にしない）

HERE = Path(__file__).resolve().parent
app = Flask(__name__)
kit = PasskeyKit(app, Config(
    app_name="Passkey Vault Kit",                              # パスキーの画面に出る名前
    rp_id=DOMAIN,
    client_ip_header="CF-Connecting-IP" if BEHIND_CLOUDFLARE else None,
    data_dir=os.environ.get("PKV_DATA", HERE / "data"),        # DB・秘密鍵・初期設定コードの置き場所（このファイルの隣の data）
    reauth_seconds=int(os.environ.get("PKV_REAUTH", 600)),
))


@app.get("/")
def index():
    return kit.page("index.html")  # ログイン後の画面（ログインしていなければ部品がログイン画面へ回す）


# アプリ自身の API の見本：ログインしている人だけ
@app.get("/api/hello")
@kit.login_required
def hello():
    u = kit.current_user()
    return {"name": u["name"], "admin": u["admin"]}


if __name__ == "__main__":
    # 手元で試すための起動（公開するときは README の「公開する」のとおり waitress で起動する）
    app.run("127.0.0.1", int(os.environ.get("PORT", 5200)), debug=False)
