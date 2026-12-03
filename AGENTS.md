# AGENTS.md — このリポジトリに手を入れる人（AI を含む）への覚え書き

<!-- developed by Yu-muimi (https://github.com/Yu-muimi) -->

**English:** [AGENTS.en.md](AGENTS.en.md) — Notes for anyone (including AI agents) who changes this repository: file map, rules not to break, how to test.

人向けの説明は `README.md`（数値や暗号の仕様は README の「技術的な仕様」。コードを変えたらそこも直す）。ここには「どこを・どう直すか」「壊してはいけない決まり」「試し方」だけを書く。

## ひとことで

Flask に組み込む、パスキーだけのログイン部品（パスワードレスのサービスの入り口だけ。小さく保つ）。
E2EE の暗号化 DB はない（それは前の版 V1 の passkey-vault-kit）。アプリのデータはふつうの形で DB に入る。V2 に E2EE を足さない。
サーバーは `pkvault2/`（Python）、画面は `pkvault2/web/`（素の HTML・CSS・JS。ビルドなし・外部の CDN なし）。
見本のアプリは `app.py`。依存は `requirements.txt`（Flask・webauthn・cryptography・cbor2 と、本番用の waitress。間接的に入る部品も版を固定）。画面の文は日本語。

## ファイルの地図

| ファイル | 中身 | よく触る理由 |
|---|---|---|
| `app.py` | 見本その1（完全なデモ）。公開するときに書き換えるのは上のほうの `DOMAIN`・`BEHIND_CLOUDFLARE` の2行 | 公開の設定 |
| `examples/memo/` | 見本その2：部品の上に作るアプリの手本（アプリの表・本人だけのデータ・自分の画面）。利用者のアプリはこれを写して作る想定 | 自分のアプリを作る |
| `pkvault2/__init__.py` | `PasskeyKit`：組み込み（要求ごとの確認・画面の配り方・クッキーの期限・退会の掃除） | 開けてよい場所を増やす、ヘッダーを変える |
| `pkvault2/auth.py` | API すべて（初期設定・登録・ログイン・割符・復旧・アカウント・端末・退会・パスキー・管理者）。冒頭に API の一覧 | 機能を足す・直す |
| `pkvault2/ids.py` | ユーザーID・復旧キーの照合・作業証明 | 復旧まわり |
| `pkvault2/store.py` | DB の表（`SCHEMA`）・前の版の DB に欄を足す `migrate`・秘密鍵・初期設定コード・古い記録と退会した人の削除 | 表の欄を足す |
| `pkvault2/config.py` | 設定の既定値（組み込む人が変える値だけ） | 新しい設定 |
| `pkvault2/web/login.html` `js/login.js` `css/login.css` | ログイン画面（平らなカード。色は濃紺＋ティール） | ログインまわりの画面 |
| `pkvault2/web/js/common.js` | 全画面の部品（`window.PK`）：アイコン・API・ダイアログ・メニュー・トースト・パスキー・復旧キーの枠（`recoveryBox`）・アカウント画面（`openAccount`、ログインの記録を含む）・記録の名前（`LOG_LABEL`） | 画面の部品 |
| `pkvault2/web/index.html` `js/home.js` | ログイン後（「ログイン完了！！」） | アプリごとに差し替える前提 |
| `pkvault2/web/admin.html` `js/admin.js` | 管理画面（利用者の一覧と絞り込み・1人ずつの記録と操作・全体の記録） | 管理の機能 |
| `pkvault2/web/css/app.css` `home.css` | ログイン後の見た目（色の変数は `app.css` の 1.） | 見た目 |
| `tests/test_server.py` | サーバーの試験（ソフトの認証器・一時フォルダ）。1本のスクリプトで上から順に流れる | 直したら必ず流す・足す |
| `tests/test_example.py` | 見本その2の試験（ログイン・本人だけのデータ・アカウントを消すとデータも消える） | 見本その2を直したら流す |
| `tests/softauth.py` | 試験の道具：ソフトの認証器・復旧キー・作業証明 | 試験を足す |
| `tests/dev_server.py` `tests/browser/` | 画面の確かめ用（試験用のパスキーを差し込む・本人確認は10秒・データは一時フォルダ） | 画面を触って確かめる |

## 壊してはいけない決まり

1. **書く要求は `db()` が最初に `BEGIN IMMEDIATE` を取る。** 確かめてから書く処理（初期設定コードの使用・上限の数え方）を同時に通さないため。途中で `commit()` しない（失敗の記録を残す `fail()` だけは例外）。
2. **チャレンジは `take_challenge()` で1回だけ。** 使ったものは `used_challenges` に残す。作業証明も同じ表で使い回しを防ぐ。
3. **秘密を平文で保存しない。** 初期設定コード・ユーザーID・復旧キーの照合は HMAC（`ids.subkey` / `store.setup_hash`）。ユーザーIDの表示用は AES-GCM の暗号文。復旧キーそのものはサーバーに届かない（端末の `PK.recovery.auth` が作った値だけ）。
4. **端末とサーバーの復旧キーの作り方を合わせる。** `common.js` の `recovery.auth`（HKDF-SHA256、salt=`pkvault2`、info=`recovery/auth`）と `tests/test_server.py` の `rauth` は同じ計算。変えると既存の復旧キーが全部使えなくなる。
5. **管理者は1人（初期設定コードで登録した人）。** 管理者を増やす・招待する機能は入れない方針。管理者は止められない・消せない・退会できない（`target_user`・`withdraw`）。
6. **一般のアカウントに管理画面の存在を見せない。** `/admin` と `/api/admin/*` は管理者以外に 404。
7. **重要な操作は `guard(recent=True)`。** パスキーの追加・削除、期間を延ばす、復旧キーの作り直し、端末のログアウト、退会、管理者の操作。端末は 403 `reauth` を受けたら `pk.withReauth` で確かめてやり直す。
8. **復旧モードは別の割符（`scope='recovery'`）。** `logged_in()` は復旧モードを含まない。復旧モードで使えるのは `/api/recovery/*` だけ。
9. **物理のセキュリティキーは2本必須。** 1本目は `pending=1`（ログインにも本人確認にも使えない）、2本目で両方 `pending=0`。2本のうち1本だけ消すことはできない（まとめて消すか、3本目を足す）。登録・初期設定・復旧のときは1本でもよい（ないとログインできないため）。
10. **退会は `delete_after` に期限を入れて、すべての割符を消す。** 期限までにパスキーでログイン（か復旧）すると取り消し。期限を過ぎた人は `store.purge_withdrawn`（起動時と1時間ごと）で完全に消す。
11. **ユーザー名は自由だが、画面に出すときは必ず `esc()` か `textContent`。** `innerHTML` に生の値を入れない。ユーザーIDはアカウント画面でふだん伏せ字。
12. **画面に絵文字を使わない。** アイコンは同梱の Font Awesome の solid だけ（`common.js` の `FA` に短い名前を足して使う。brands のアイコン、たとえば `usb` は入っていない）。外部の CDN を読まない（CSP が `'self'` だけ）。
13. **各コードの先頭の MIT の表記（`SPDX-License-Identifier: MIT`・`Copyright (c) 2026 Yu-muimi`）を消さない。** 新しく作るファイルにも同じ3行を入れる（HTML は `<!DOCTYPE html>` の次の行）。
14. **このリポジトリの作者の印を消さない。** HTML の `<!-- developed by Yu-muimi (https://github.com/Yu-muimi) -->`（head とフッターの近く）、フッターの `developed by Yu-muimi`、各ファイル冒頭の注記。（部品を使って作られたサービスで消すのは自由。README の「お願い」を参照）
15. **復旧キーを控えることを強制しない。** 伝えるのは最初に1回、短く正直に（「すべての鍵をなくすと運営者にも戻せない」）。「控えましたか？」の確認で先へ進めなくする作りにしない。最後の4文字の照合は任意のまま。復旧キーをファイルに書き出す機能（ダウンロード）は置かない（どこに・どんな形で控えるかは本人が選ぶ。置けるのはコピーだけ）。
16. **記録の見せ方。** 本人の記録（`/api/account/log`）には、本人のユーザーIDへの復旧の失敗も出すが、試した側の接続元・端末は出さない。管理者が1人ずつ見る記録（`/api/admin/users/<番号>/log`）も同じ扱いで、管理者の操作（利用停止・再開）の行に管理者の接続元・端末を出さない。全体の記録（`/api/admin/log`）は、どの利用者にも結びつかないものだけにし、`uid:` の照合用の値を出さない。管理者にパスキーの追加や復旧キーの作り直しの手段を足さない（運営者は復旧の合鍵を持たない）。

## よくある変更の手順

- **利用者のアプリを作る**：`examples/memo/` を写して書き換える。表には `user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE`、API には `@kit.login_required`、読み書きは `kit.current_user()["id"]` で絞る、書いたら `kit.db().commit()`。README の「自分のアプリを作る」の決まりを守る。
- **API を足す**：`auth.py` に関数を書き、印（`@guard()` など）を付ける。ログイン前にも使う API なら、`__init__.py` の `_need_auth` で通す場所に入れる。冒頭の API の一覧にも1行足す。試験を足す。
- **表に欄を足す**：`store.py` の `SCHEMA` に足し、前の版の DB 向けに `migrate()` へ `ALTER TABLE … ADD COLUMN` を足す（足すだけ。消したり変えたりしない）。試験に「前の版の DB」の項目も足す。
- **画面の文や部品を変える**：HTML の `?v=` の番号を上げる（ブラウザーの控えを使わせないため）。
- **色を変える**：ログイン画面は `login.css` の `:root`、ログイン後は `app.css` の `:root`。どちらも平ら（グラデーション・光・影なし）を保つ。
- **アイコンを変える**：`tools/make_icons.py` を直して流す（Pillow が要る）。
- **画面を変えたら README の写真も撮り直す**：`tests/dev_server.py` を動かし、スマホの幅（375x812）で撮って `docs/images/` の同じ名前の PNG を差し替える（ユーザー名は admin・alice のような仮の名前、余計な情報を付けない PNG に）。そのあと `tools/make_flow_images.py` で流れの図（`flow-*-ja.png`・`flow-*-en.png`）を作り直す。
- **README を変える**：日本語の `README.md` と英語の `README.en.md` の両方を直す。この覚え書きも `AGENTS.md` と `AGENTS.en.md` の両方。

## 試し方

```bash
python tests/test_server.py      # Windows では PYTHONIOENCODING=utf-8。最後に「N passed」
python tests/test_example.py     # 見本その2
python tests/dev_server.py       # http://localhost:5201。初期設定コードは起動時に出る data: のフォルダの setup-code.txt
```

- 試験は一時フォルダだけを使う。本物のデータ（`data/`）には触れない。
- 画面の確かめでは、試験用のパスキーが `localStorage`（`pkv-test-passkeys`）に残る。`window.__pkTest.clear()` で消せる。`window.__pkTest.pick = 'パスキーの id'` で次に使うものを選べる。「セキュリティキーを追加」のときは物理キーのふりをする。
- 画面を変えたら、スマホの幅（375px）で、はみ出し・重なりがないことを数値で確かめる。

## してはいけないこと

- データ（`data/`）・`secret.key`・`setup-code.txt` を git に入れない（`.gitignore` 済み）。
- 公開（GitHub への送信）は持ち主の指示があるときだけ。作者は `Yu-muimi`（noreply のアドレス）。本名・個人のメールを入れない。
- `LICENSE`（MIT・Copyright Yu-muimi）の文を書き換えない。利用の条件とお願いは README の「ライセンスと利用のお願い」に書く。
- パスキーは IP アドレスでは使えない（WebAuthn の決まり）。LAN で動かす相談には README の「LAN（ローカルの IP アドレス）で使えるか」の方法を案内する。
- 機能を大きく増やさない。この部品は入り口だけ。ほかの機能は、使う開発者が足す前提で小さく保つ、という持ち主の方針。
