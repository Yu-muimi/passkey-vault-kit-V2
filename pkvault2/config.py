# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Yu-muimi
# passkey-vault-kit-V2 — https://github.com/Yu-muimi （ライセンスの全文は LICENSE）
"""設定：組み込むアプリごとに変える値。ここにない値は部品の中で決めている（変えないほうが安全なもの）

developed by Yu-muimi (https://github.com/Yu-muimi)
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class Config:
    # ---- アプリの名前と場所
    app_name: str = "My App"            # パスキーの画面に出る名前（RP の名前）
    rp_id: Optional[str] = None         # 本番のドメイン（例 app.example.com）。決めたら、パスキーはそのドメインでだけ使う。
                                        # None なら localhost でだけ使える（開発用。http でも動く）
    data_dir: str | Path = "data"       # DB・サーバー秘密鍵・初期設定コードを置くフォルダ
    db_name: str = "pkvault2.db"

    # ---- 登録
    open_registration: bool = True      # 管理者の登録が済んだあと、だれでも新規登録できるか
    name_max: int = 20                  # ユーザー名（自由）の長さの上限
    register_net_hour: int = 3          # 同じネットワークから1時間に作れるアカウントの数
    register_global_hour: int = 30      # 全体で1時間に作れるアカウントの数（一斉登録だけを止める安全弁）

    # ---- ログインを保つ期間（本人が選ぶ。0＝毎回＝ブラウザーを閉じるまで）。延ばすときはパスキーで確かめる
    session_choices: tuple = (0, 1, 7, 30)
    session_default: int = 1
    session_max_days: int = 90          # 使い続けていても、ログインからこの日数で再ログイン
    every_time_idle_days: int = 1       # 「毎回」でも、使わないままこの日数で必ず切る
    reauth_seconds: int = 600           # 重要な操作の前に、これより前の確認ならもう一度パスキーで確かめる

    # ---- 退会（すぐにログアウト。この日数のあとに完全に削除。それまでにパスキーでログインすれば取り消せる）
    withdraw_days: int = 30

    # ---- 復旧（ユーザーID＋復旧コード → 15分だけ「新しいパスキーの登録」ができる）
    recovery_ttl: int = 15 * 60
    pow_bits: int = 16                  # 復旧の作業証明の基本の難しさ（ブラウザーで1〜2秒）
    recover_net_15min: int = 5          # 同じネットワークから15分にこの回数失敗 → 待たせる
    recover_net_day: int = 20           # 同じネットワークから1日にこの回数失敗 → 24時間止める
    recover_account_hour: int = 5       # 同じユーザーIDへの失敗が1時間にこの回数 → そのIDの復旧を1時間止める
    recover_global_hour: int = 500      # 全体で1時間にこの回数失敗 → 復旧の受付を一時停止

    # ---- 総当たり
    fail_10min: int = 10                # 同じネットワークから10分にこの回数ログインに失敗したら待たせる
    client_ip_header: Optional[str] = None  # 前に置いた中継が付ける接続元のヘッダー（例 "CF-Connecting-IP"）。
                                            # 中継がないのに決めると、だれでも偽れるので決めないこと

    # ---- ログインなしで開ける場所（ログイン画面・その部品）。ここにない場所は、ログインしていなければログイン画面へ
    open_paths: tuple = ("/login", "/manifest.webmanifest", "/favicon.ico")
    open_prefixes: tuple = ("/css/", "/js/", "/vendor/", "/icons/")
