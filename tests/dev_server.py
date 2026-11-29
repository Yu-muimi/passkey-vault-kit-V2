# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Yu-muimi
# passkey-vault-kit-V2 — https://github.com/Yu-muimi （ライセンスの全文は LICENSE）
"""画面の確かめ用の起動：試験用のパスキーを配り、データは一時フォルダー（終わったら消える）

  python tests/dev_server.py      … http://localhost:5201 （本人確認の期限は10秒）
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
tmp = tempfile.mkdtemp(prefix="pkvault2-dev-")
os.environ.update(PKV_DATA=tmp, PKV_REAUTH=os.environ.get("PKV_REAUTH", "10"))
print("data:", tmp, flush=True)

from flask import send_from_directory  # noqa: E402

from app import app, kit  # noqa: E402

kit.config.open_prefixes += ("/__test/",)  # 試験用のパスキーはログイン前の画面でも使う

TAG = '<script type="module" src="/__test/install.mjs"></script>'


@app.get("/__test/<name>")
def test_files(name):
    return send_from_directory(Path(__file__).parent / "browser", name, mimetype="text/javascript", max_age=0)


@app.after_request
def inject(resp):
    # 画面に試験用のパスキーを差し込む（本番では配らない）
    if "text/html" in (resp.headers.get("Content-Type") or ""):
        resp.direct_passthrough = False
        resp.set_data(resp.get_data(as_text=True).replace("<!-- test -->", TAG))
    return resp


try:
    app.run("127.0.0.1", int(os.environ.get("PORT", 5201)), debug=False)
finally:
    shutil.rmtree(tmp, ignore_errors=True)
