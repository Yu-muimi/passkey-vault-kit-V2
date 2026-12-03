# AGENTS.en.md — Notes for anyone (including AI agents) who changes this repository

<!-- developed by Yu-muimi (https://github.com/Yu-muimi) -->

**日本語:** [AGENTS.md](AGENTS.md)

User-facing documentation is in `README.en.md` / `README.md` (exact values and cryptography are in the README's "Technical specification"; update it when the code changes). This file covers only where to edit, the rules not to break, and how to test.
The code comments and UI text are in Japanese.

## In one line

A passkey-only sign-in component for Flask (just the entrance of a passwordless service — keep it small).
There is no E2EE database (that is the earlier V1, passkey-vault-kit); app data is stored as is. Do not add E2EE to V2.
Server: `pkvault2/` (Python). Pages: `pkvault2/web/` (plain HTML/CSS/JS, no build step, no external CDN).
Sample app: `app.py`. Dependencies are in `requirements.txt` (Flask, webauthn, cryptography, cbor2 and waitress for production; indirect dependencies are pinned too).

## File map

| File | Contents | Typical reason to touch |
|---|---|---|
| `app.py` | Sample 1 (complete demo). For publishing, only the `DOMAIN` and `BEHIND_CLOUDFLARE` lines near the top change | publishing settings |
| `examples/memo/` | Sample 2: the model for apps built on the kit (own table, per-user data, own page). Users are expected to copy it | building your own app |
| `pkvault2/__init__.py` | `PasskeyKit`: integration (per-request checks, serving pages, cookie lifetime, purging deleted accounts) | open more paths, change headers |
| `pkvault2/auth.py` | All APIs (setup, sign-up, sign-in, sessions, recovery, account, devices, deletion, passkeys, admin). API list at the top | add or fix features |
| `pkvault2/ids.py` | User IDs, recovery-key verification, proof of work | recovery |
| `pkvault2/store.py` | Database schema (`SCHEMA`), `migrate` (adds columns to older databases), server secret, setup code, purging old log entries and deleted accounts | add columns |
| `pkvault2/config.py` | Default settings (only values integrators should change) | new settings |
| `pkvault2/web/login.html` `js/login.js` `css/login.css` | Sign-in page (flat card, navy + teal) | sign-in screens |
| `pkvault2/web/js/common.js` | Shared UI (`window.PK`): icons, API, dialogs, menus, toasts, passkeys, recovery-key box (`recoveryBox`), account dialog (`openAccount`, including the sign-in log), log event names (`LOG_LABEL`) | UI parts |
| `pkvault2/web/index.html` `js/home.js` | Signed-in page ("ログイン完了！！") | meant to be replaced per app |
| `pkvault2/web/admin.html` `js/admin.js` | Admin page (user list and filter, per-user log and actions, site-wide log) | admin features |
| `pkvault2/web/css/app.css` `home.css` | Look of the signed-in pages (color variables in section 1 of `app.css`) | styling |
| `tests/test_server.py` | Server tests (software authenticator, temp folder only). One script, runs top to bottom | run after every change, add tests |
| `tests/test_example.py` | Sample 2 tests (sign-in, per-user data, data removed with the account) | run after changing sample 2 |
| `tests/softauth.py` | Test helpers: software authenticator, recovery keys, proof of work | adding tests |
| `tests/dev_server.py` `tests/browser/` | Screen-check server (injects a software passkey, 10 s re-auth window, temp data) | check pages by hand |

## Rules not to break

1. **Write requests take `BEGIN IMMEDIATE` first in `db()`.** Check-then-write logic (using the setup code, counting limits) must not run concurrently. Do not `commit()` midway (except `fail()`, which records failures).
2. **Challenges are single-use via `take_challenge()`.** Used ones are stored in `used_challenges`; proof-of-work tokens use the same table.
3. **Never store secrets in plain text.** Setup code, user ID and recovery key are verified via HMAC (`ids.subkey` / `store.setup_hash`). The displayable user ID is AES-GCM encrypted. The recovery key never reaches the server (only the value produced by `PK.recovery.auth`).
4. **Keep the browser and server recovery derivation identical.** `recovery.auth` in `common.js` (HKDF-SHA256, salt=`pkvault2`, info=`recovery/auth`) and `rauth` in `tests/test_server.py` compute the same thing. Changing it invalidates every existing recovery key.
5. **There is one admin (the person who used the setup code).** Adding or inviting admins is intentionally not supported. The admin cannot be suspended, deleted, or delete their own account (`target_user`, `withdraw`).
6. **Regular accounts must not learn the admin page exists.** `/admin` and `/api/admin/*` return 404 to non-admins.
7. **Sensitive operations use `guard(recent=True)`:** adding/removing passkeys, extending the session period, regenerating the recovery key, signing out devices, deleting the account, admin actions. On 403 `reauth`, the page re-authenticates via `pk.withReauth` and retries.
8. **Recovery mode is a separate session (`scope='recovery'`).** `logged_in()` excludes it; only `/api/recovery/*` works in it.
9. **Hardware security keys require two.** The first is `pending=1` (cannot sign in or re-authenticate); the second sets both to `pending=0`. You cannot delete one of exactly two (delete both together, or add a third). At sign-up, setup and recovery a single key is allowed (otherwise the user could not sign in).
10. **Account deletion sets `delete_after` and removes all sessions.** Signing in (or recovering) before the deadline cancels it. Expired accounts are erased by `store.purge_withdrawn` (on start and hourly).
11. **User names are free-form, so always render them with `esc()` or `textContent`.** Never put raw values into `innerHTML`. The user ID is masked in the account dialog by default.
12. **No emoji in the UI.** Icons come only from the bundled Font Awesome solid set (add a short name to `FA` in `common.js`; brand icons such as `usb` are not included). Do not load from external CDNs (the CSP allows `'self'` only).
13. **Keep the MIT header at the top of every code file (`SPDX-License-Identifier: MIT`, `Copyright (c) 2026 Yu-muimi`).** Add the same three lines to new files (in HTML, right after `<!DOCTYPE html>`).
14. **Keep this repository's author marks:** the HTML comments `<!-- developed by Yu-muimi (https://github.com/Yu-muimi) -->` (in the head and near the footer), the footer text `developed by Yu-muimi`, and the notes at the top of each file. (Services built with the component may remove them; see the request in the README.)
15. **Do not force users to save the recovery key.** Say it once, briefly and honestly ("if you lose every key, the operator cannot restore it"). Never block progress behind a "did you save it?" check; the last-four-characters check stays optional. Do not add a way to download the recovery key as a file (where and how to keep it is the user's choice; only a copy button is offered).
16. **How logs are shown.** The user's log (`/api/account/log`) includes failed recovery attempts on their user ID, but never the attempt's network or device. The admin's per-user log (`/api/admin/users/<id>/log`) follows the same rule, and admin actions (suspend / resume) never show the admin's network or device. The site-wide log (`/api/admin/log`) holds only events not tied to any user and never shows `uid:` lookup values. Do not give the admin a way to add passkeys or regenerate recovery keys (the operator holds no spare key).

## Common changes

- **Build a user's app:** copy `examples/memo/` and change it. Tables get `user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE`, APIs get `@kit.login_required`, reads and writes are filtered by `kit.current_user()["id"]`, and writes end with `kit.db().commit()`. Follow the rules in the README's "Building your own app".
- **Add an API:** write the function in `auth.py` with a guard (`@guard()` etc.). If it must work before sign-in, allow it in `_need_auth` in `__init__.py`. Add a line to the API list at the top. Add tests.
- **Add a column:** add it to `SCHEMA` in `store.py`, and add an `ALTER TABLE … ADD COLUMN` to `migrate()` for older databases (only add; never drop or change). Add an "older database" test too.
- **Change page text or parts:** bump the `?v=` numbers in the HTML so browsers do not use cached files.
- **Change colors:** sign-in page in `:root` of `login.css`, signed-in pages in `:root` of `app.css`. Keep them flat (no gradients, glows or shadows).
- **Change the icon:** edit and run `tools/make_icons.py` (needs Pillow).
- **Re-capture the README screenshots after changing pages:** run `tests/dev_server.py`, capture at phone size (375x812) and replace the PNGs of the same name in `docs/images/` (use placeholder names such as admin and alice, and save PNGs without extra metadata). Then rebuild the flow diagrams (`flow-*-ja.png`, `flow-*-en.png`) with `tools/make_flow_images.py`.
- **Change documentation:** update both `README.md` (Japanese) and `README.en.md` (English), and both `AGENTS.md` and `AGENTS.en.md`.

## How to test

```bash
python tests/test_server.py      # on Windows set PYTHONIOENCODING=utf-8; ends with "N passed"
python tests/test_example.py     # sample 2
python tests/dev_server.py       # http://localhost:5201; the setup code is in setup-code.txt in the "data:" folder printed at start
```

- Tests use a temp folder only and never touch real data (`data/`).
- In the screen check, software passkeys persist in `localStorage` (`pkv-test-passkeys`). `window.__pkTest.clear()` removes them; `window.__pkTest.pick = '<passkey id>'` selects the next one to use. "Add security key" makes it act as a hardware key.
- After changing pages, check numerically at phone width (375 px) that nothing overflows or overlaps.

## Do not

- Commit `data/`, `secret.key` or `setup-code.txt` (already in `.gitignore`).
- Publish (push to GitHub) unless the owner says so. The author is `Yu-muimi` (noreply address); never include a real name or personal email.
- Edit the text of `LICENSE` (MIT, Copyright Yu-muimi). Usage conditions and requests belong in the README's license section.
- Expect passkeys to work on IP addresses (a WebAuthn rule). For LAN questions, point to the README's LAN section.
- Grow the feature set much. This component is only the entrance; the owner's policy is to keep it small and leave other features to the developers who use it.
