# passkey-vault-kit-V2 (pkvault2)

<!-- developed by Yu-muimi (https://github.com/Yu-muimi) -->

**日本語:** [README.md](README.md)

A small drop-in kit for Flask: **passwordless sign-in with passkeys only, with user accounts and an admin.**
It ships with ready-to-use pages (sign-in, a signed-in page, an account dialog and an admin page). What happens after sign-in is up to your app.

> **This is a passkey / passwordless sign-in component. It does not include an E2EE (end-to-end encrypted) database.**
> The kit only takes care of who is signed in. Data your app stores goes into the server's database as is (anyone who can read the server's database can read it).
> If you need an E2EE database, use the earlier version (V1, legacy), [passkey-vault-kit](https://github.com/Yu-muimi/passkey-vault-kit).

> **Includes a complete demo you can try right away:** `app.py` alone runs the whole flow — setup, sign-up, sign-in, recovery,
> account dialog and admin page. On your own computer (`localhost`) you can try it without a domain.
>
> **To let other people use it (to publish it), you need your own domain and HTTPS.** By the rules of passkeys it does not work on an
> IP address (`192.168.…` etc.). See "[Publishing](#publishing)" and "[Can it run on a LAN IP address?](#can-it-run-on-a-lan-ip-address)".

- No passwords: sign-up and sign-in use passkeys only (biometrics or a PIN). No user name is typed at sign-in.
- The first admin is created with a setup code: on start, a one-time code is written to `data/setup-code.txt` on the server.
  Whoever registers with it becomes the admin, and the file is deleted.
- After that, anyone can sign up with a free-form user name (up to 20 characters). Regular accounts never see the admin page.
- User ID: a unique 12-character ID (`XXXX-XXXX-XXXX`) is assigned automatically. It identifies the account in place of an email address (it is never used for contact);
  knowing it alone is not enough to sign in or recover. Because it is one half of the recovery pair, it is masked in the account dialog until the eye button is pressed.
- Recovery key: at sign-up, the browser generates a 24-character recovery key and shows it once. Saving it is up to the user
  (nothing forces it; an optional check of the last four characters is offered).
  Only a copy button is provided, never a file download: where and how to keep it (paper, a password manager, …) is the user's choice. If every passkey is lost,
  the user ID plus the recovery key lets the user enroll a new passkey. The recovery key itself never reaches the server.
- Account dialog: change the user name; choose how long to stay signed in (every time / 1 / 7 / 30 days, default 1 day; extending
  requires a passkey check); add and remove passkeys; list signed-in devices, sign out one device or all other devices;
  regenerate the recovery key; delete the account.
- Hardware security keys (USB / NFC) require two: the first one is "on hold" until a second one is registered, so losing one key does not lock you out.
- Account deletion: signs out every device immediately and erases the account after 30 days. Signing in with a passkey before then cancels it.
- Sign-in log: users see their own log in the account dialog (400 days), including failed recovery attempts on their user ID.
- Admin page (admin only): user list (can be narrowed to suspended users). Tap a user to see their details, sign-in log, and suspend / resume / delete.
  Below it, a site-wide log of events not tied to any user (failed sign-ins and recoveries, server secret changes, deleted users, 24-hour counts). Even the admin cannot add someone's passkey or regenerate their recovery key.

V2 takes the earlier version with the E2EE database (V1), removes the encryption part and keeps only the sign-in entrance.
It is intentionally small; anything else is left to the developer who uses it.

> Not independently audited. Read "What it protects / what it does not" before using it.

---

## Screens and how it is used

Real screens (captured at phone width), connected in the order they are used. All of them are the kit's own pages, used as is (sample 1). The UI text is in Japanese.

<img src="docs/images/flow-start-en.png" alt="First-time setup: enter the setup code and a user name, the user ID and recovery key are shown (saving them is up to you), signed in (admin menu)">

<img src="docs/images/flow-signup-en.png" alt="Sign-up: sign-in page, choose a user name, the user ID and recovery key are shown (saving them is up to you), signed in">

<img src="docs/images/flow-recover-en.png" alt="Recovery: enter the user ID and recovery key, 15-minute recovery mode, a new recovery key (the old one stops working), signed in">

Pages after signing in:

| Account | Account (devices, sign-in log) |
|:---:|:---:|
| <img src="docs/images/account.png" width="240" alt="Account dialog: user name, masked user ID, how long to stay signed in, passkeys"> | <img src="docs/images/account-devices.png" width="240" alt="Lower part of the account dialog: signed-in devices, the sign-in log (failed recovery shown in red), recovery key"> |

| Admin page (admin only) | Admin page (after tapping a user) |
|:---:|:---:|
| <img src="docs/images/admin.png" width="240" alt="Admin page: list of users (with a filter for suspended users), site-wide log"> | <img src="docs/images/admin-user.png" width="240" alt="After tapping a user on the admin page: their details, suspend and delete, sign-in log"> |

The user IDs, recovery keys and setup code in the images are throwaway values from a test server.

## Contents

| Path | Role |
|---|---|
| `app.py` | Sample 1: an app that only shows "ログイン完了！！" ("Signed in!") after sign-in (a complete demo) |
| `examples/memo/` | Sample 2: a private memo pad (how to build your own app on top of the kit) |
| `pkvault2/` | Server side (Flask): setup, sign-up, sign-in, per-device sessions, recovery, account, passkeys, deletion, admin API, database |
| `pkvault2/web/` | Pages: `login.html` (sign-in, sign-up, setup, recovery), `index.html` (signed in), `admin.html` (admin), `js/common.js` (dialogs, menus, passkeys, recovery key, account dialog) |
| `tests/` | Tests (174 for the kit, 18 for sample 2) and a screen-check server with a software passkey |
| `tools/make_icons.py` | Generates the app icon (a flat key) |
| `docs/images/`, `tools/make_flow_images.py` | Screenshots for the README and the flow diagrams that connect them with arrows (re-run the script after re-capturing the screenshots) |
| `AGENTS.en.md` ([日本語](AGENTS.md)) | Notes for people (and AI agents) who change the code: rules, where to edit, how to test |

The UI text is in Japanese.

## Requirements

- Server: Python 3.10+ (Windows, macOS, Linux).
- Browser: one that supports passkeys (recent Safari, Chrome, Edge, Firefox).
- Passkeys work only on **a domain name over HTTPS**, or on **localhost** during development (plain HTTP is fine there). They do not work on IP addresses.

## Trying it (on your own computer)

1. **Install Python** 3.10 or later from [python.org](https://www.python.org/downloads/). On Windows, tick "Add python.exe to PATH" on the first screen of the installer.
2. **Get this repository**: "Code" → "Download ZIP" on GitHub and unzip it, or `git clone` it.
3. **Install the dependencies in that folder** (once):

   Windows (PowerShell):

   ```powershell
   python -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   ```

   macOS / Linux:

   ```bash
   python3 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   ```

4. **Start it**: `.venv\Scripts\python app.py` on Windows, `.venv/bin/python app.py` on macOS / Linux. Press Ctrl+C there to stop.
5. Open `http://localhost:5200`; the first-time setup screen appears.
   - Enter the code from `data/setup-code.txt` (in the `data` folder created next to `app.py`) and a user name, then create a passkey. You are the admin (the file is deleted).
   - The user ID and recovery key are shown next. Saving them is up to you (you can check what you saved by typing the last four characters).
6. To try another user, open it in a different browser (or a private window) and use "新規登録" (sign up).
7. To try recovery, use "パスキーをなくしたとき" (lost my passkey) on the sign-in screen with the user ID and recovery key.

- Sample 2 (memo pad) starts the same way with `.venv\Scripts\python examples\memo\app.py` (macOS / Linux: `.venv/bin/python examples/memo/app.py`); open `http://localhost:5300`. Its data goes to `examples/memo/data`.
- To start over, stop it and delete the `data` folder (this deletes every account — only do this while trying it out).

## Building your own app

The quickest way is to copy `examples/memo/` (sample 2) and change it. It has only four files:

| File | Role |
|---|---|
| `examples/memo/app.py` | Plugs in the kit, creates the app's own table (`memos`) and its APIs |
| `examples/memo/pages/home.html` | The signed-in page (reuses the kit's look and menu) |
| `examples/memo/static/memo.js` | Page behavior (talks to the server through `PK.api`) |
| `examples/memo/static/memo.css` | Styles specific to this app |

Rules to follow (sample 2 follows all of them):

- **Put `@kit.login_required` on APIs that only signed-in users may use.** Use `@kit.admin_required` for admin-only APIs and `@kit.recent_auth_required` to require a fresh passkey check before sensitive actions.
- **Store data together with the signed-in user's number (`kit.current_user()["id"]`) and filter by it when reading and deleting.** That way nobody can see or delete other people's data.
- **Give your tables `user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE`.** When an account is deleted (by the user or the admin), its data goes with it. Numbers of deleted users are never reused.
- **Call `kit.db().commit()` after writing.** Uncommitted changes are rolled back at the end of the request.
- **Put page scripts in separate files.** Inline `<script>…</script>` is blocked by the security policy (CSP), and scripts or CSS from other sites cannot be loaded (keep everything in your folder).
- **Insert user-written text with `textContent` (`PK.el(…, { text: … })`).** Putting it into `innerHTML` would let others run scripts on someone's screen.
- **Call state-changing APIs with `PK.api(…, { method: 'POST', body: … })`.** It sends JSON; the kit refuses requests from other sites, and sends the user to the sign-in page when the session has expired.

The smallest integration:

```python
from flask import Flask
from pkvault2 import PasskeyKit, Config

app = Flask(__name__)
kit = PasskeyKit(app, Config(app_name="My App", data_dir="data"))

@app.get("/api/hello")
@kit.login_required
def hello():
    return kit.current_user()       # {"id": 2, "name": "alice", "admin": false}
```

- Requests without a session get 401 for APIs and are redirected to the sign-in page for pages (except `Config.open_paths`).
- UI helpers in `/js/common.js` (`PK`): `PK.api`, `PK.el`, `PK.dialog`, `PK.confirm`, `PK.toast`, `PK.menu`, `PK.openAccount` (account dialog), `PK.logout`, …
- Main settings (`pkvault2/config.py`): `app_name`, `rp_id`, `open_registration`, `name_max`, `session_choices` / `session_default` (1 day),
  `reauth_seconds`, `withdraw_days` (30), `recovery_ttl`, `client_ip_header`.

## Publishing

Steps to let other people use it, using Cloudflare Tunnel as the example (it safely publishes a PC or small server on a home connection).

1. **Get your own domain** and manage it with Cloudflare (point the domain's DNS to Cloudflare). Pick a name to use (e.g. `app.example.com`).
2. **Change two lines in `app.py`:**

   ```python
   DOMAIN = "app.example.com"     # the name from step 1
   BEHIND_CLOUDFLARE = True       # placed behind Cloudflare Tunnel
   ```

   - With `DOMAIN` set, passkeys work only on that domain and cookies are sent over HTTPS only. Any other host name (an IP address etc.) does not even open the pages.
   - Set `BEHIND_CLOUDFLARE` to `True` only when traffic comes through a relay such as Cloudflare Tunnel (setting it without one lets anyone spoof the client address).
3. **Start it with the production server** (in the folder with `app.py`):

   Windows:

   ```powershell
   .venv\Scripts\waitress-serve --listen=127.0.0.1:5200 app:app
   ```

   macOS / Linux:

   ```bash
   .venv/bin/waitress-serve --listen=127.0.0.1:5200 app:app
   ```

   - `python app.py` is for trying it locally. For publishing, use waitress (included in `requirements.txt`).
   - It listens on `127.0.0.1` only, so nobody can connect directly from outside (Cloudflare Tunnel is the only way in).
   - To start it automatically after a reboot, register it with Task Scheduler on Windows or systemd on Linux.
4. **Connect Cloudflare Tunnel:** in the Cloudflare dashboard (Zero Trust → Networks → Tunnels), create a tunnel and install `cloudflared` on that machine as instructed. Set the public hostname to the name from step 1 and the service to `http://127.0.0.1:5200`. (Dashboard names may change over time.)
5. **Register the first admin:** open `https://app.example.com` and register with the code in `data/setup-code.txt` on the server. Do this right after publishing so nobody beats you to it (once `DOMAIN` is set, setup cannot be done on localhost).
6. **Back up** the `data` folder (database and `secret.key`) to another place regularly. Stopping the server before copying the database is the safest.
   - Losing `secret.key` signs everyone out **and makes user IDs unreadable and recovery keys unverifiable**. Keep it safe, separately from the database.
7. **Terms of service / privacy policy:** if anyone can sign up, prepare them yourself as needed (not included in this kit).

Other relays (your own HTTPS reverse proxy, etc.) also work: set `DOMAIN`, and put the name of the client-address header your relay adds into `client_ip_header`.


### Protecting the server (keeping `secret.key` from leaking)

If the server itself is compromised (someone can read its files), `secret.key` and the database leak too: they are ordinary files, readable by anyone who gains the app's permissions. These measures make that less likely:

- Do not expose the server directly to the internet. As in the steps above, put it behind a relay such as Cloudflare Tunnel and listen on `127.0.0.1` only.
- Keep the OS and software up to date, and do not open ports you do not need.
- Make the `data` folder accessible to its owner only (on Linux / macOS the folder is created with permission 700, and `secret.key`, the database and the setup code with 600). Run the app as a dedicated user without admin rights.
- Encrypt backups of `secret.key` and keep them somewhere other than the server.

What a leak does and does not allow:

- **Possible:** forging login cookies, reading stored user IDs, and testing recovery-key guesses offline. However, signing in also needs the session token stored in the server's table, so `secret.key` alone does not let anyone impersonate an arbitrary user, and a 120-bit recovery key cannot realistically be guessed. Since a compromised server lets an attacker rewrite the database and code anyway, treat it as "the whole server was compromised".
- **Not leaked:** passkey private keys (the server holds only public keys; private keys stay on users' devices or in their passkey managers), recovery keys themselves (they never reach the server), and passwords (there are none).

If you suspect a leak:

1. Stop the server and close the hole that was used to get in.
2. Delete `secret.key` and restart; a new one is created (`secret:changed` is written to the auth log; if you see it without having replaced the key yourself, someone else did). Everyone is signed out, and the old user IDs and recovery keys stop working.
3. Ask users to sign in again with their passkeys (passkeys keep working). Opening the account dialog assigns a new user ID automatically and shows "no usable recovery key", from where they create a new recovery key.
   - Old recovery keys no longer work, so until a user does this, losing their passkeys means losing the account. Tell users to do it soon.

## Can it run on a LAN IP address?

**Not with passkeys.** Opening it as `http://192.168.0.10:5200` will not work. This is a WebAuthn rule, not a V2 limitation:
a passkey is bound to a domain name, browsers do not accept an IP address for that, and HTTPS is required (localhost is the only exception).

What V2 does on an IP address:

- Without `DOMAIN` (`rp_id`): the page opens but says passkeys cannot be used here and asks you to open `http://localhost:…`.
- With it: any host name other than that domain and localhost gets a 404.

Ways to use it inside a LAN:

| Option | Good for | Effort |
|---|---|---|
| `http://localhost:5200` on the same computer | development, trying it alone | none |
| Point a name on your own domain (e.g. `app.home.example.com`) at the LAN IP and serve HTTPS with a real certificate | home or office LAN only | DNS and a certificate (e.g. Let's Encrypt DNS challenge) |
| A VPN name and certificate such as Tailscale (`*.ts.net`) | your own devices, also from outside | install the VPN |
| Publish through a relay such as Cloudflare Tunnel | a public service | the "Publishing" steps |

- In every case, put that name in `DOMAIN` (`rp_id`).
- Self-signed certificates or `.local` names can work, but every device has to trust the certificate, which is especially painful on phones.
- Passkeys are bound to the name: if you change it later, old passkeys stop working. Users can create new ones with their user ID and recovery key.

## Troubleshooting

| What happened | What to do |
|---|---|
| "この場所ではパスキーを使えません" (passkeys cannot be used here) | You opened it by IP address or by a name other than `DOMAIN`. Use `http://localhost:5200` locally, or `https://your-domain` once published |
| Cannot find `setup-code.txt` | It is in the `data` folder next to `app.py`. It is deleted once the admin registers. If you deleted it before that, restart and a new code is created |
| The setup code is "wrong" | Enter the code exactly as in the file (case and `-` do not matter). After repeated mistakes you have to wait a while |
| "時間がたちすぎました" (too much time passed) | The passkey prompt stayed open for more than 5 minutes. Press the button again |
| "先に今のパスキーで確かめてください" (confirm with your passkey first) | A re-check before a sensitive action. Complete the passkey prompt that appears |
| A user lost every passkey | Use "パスキーをなくしたとき" on the sign-in screen with the user ID and recovery key |
| The admin lost both passkeys and the recovery key | There is no way to recover. Deleting the `data` folder starts over and deletes every account |
| Change the port (5200) | Locally, set the `PORT` environment variable; when published, change `--listen=127.0.0.1:<port>` (and the Cloudflare Tunnel service) |
| Everyone got signed out | `secret.key` may have been deleted or replaced. Restore it from your backup |

## Updating to a new version

1. Stop the server and back up the `data` folder.
2. Replace everything except the `data` folder with the new version, and run `pip install -r requirements.txt` again.
3. Start it and check that you can sign in.

- Copy your own `app.py` and pages elsewhere before replacing, and put them back afterwards.
- Versions that add columns add them automatically on start (no log entries are removed; `store.migrate`).

## Technical specification

Every value here matches the code (`pkvault2/`). If you change one, update both the code and this section.

### Diagrams

#### Sign-in and the session token

```mermaid
sequenceDiagram
  participant B as Browser
  participant S as Server
  participant D as Database (sessions table)
  B->>S: Prepare sign-in
  S-->>B: Challenge (valid 5 min, single use)
  Note over B: Unlock the device and sign with the passkey
  B->>S: Send the signature
  S->>S: Verify it with the public key (also origin, RP ID, userHandle)
  S->>D: Store the token's SHA-256 fingerprint and last-used time
  S-->>B: Cookie pkv_session (the token etc., signed with HMAC-SHA256)
  B->>S: Later requests (with the cookie)
  S->>D: Match the fingerprint and check expiry, suspension and that the passkey still exists
  Note over S,D: Sign-out, signing out a device and suspension delete the row (revoked at once)
```

#### How the recovery key is stored

```mermaid
flowchart TD
  subgraph device["Device (browser)"]
    rc["Generate a 24-character recovery key (120 bits)"] --> auth["Verifier = HKDF-SHA256(code, salt = pkvault2, info = recovery/auth)"]
    rc -.-> keep["Shown once; saving it is up to the user (never sent to the server)"]
  end
  subgraph server["Server"]
    salt["Random per-user salt (16 bytes)"] --> hash["Stored = HMAC-SHA256(key derived from the server secret, salt : verifier)"]
  end
  auth -->|"only the verifier is sent"| hash
```


### Overview

| Item | Details |
|---|---|
| Server | Python 3.10+, Flask 3.1. Passkey verification by `webauthn` (py_webauthn) 3.0.1. All dependency versions pinned in `requirements.txt` |
| Pages | Plain HTML, CSS and JavaScript (no build step). Nothing is loaded from other sites. Cryptography in the browser uses WebCrypto |
| Database | **SQLite** (a single file, `data/pkvault2.db`). WAL, `foreign_keys=ON`, `secure_delete=ON`. Write requests take the write lock first with `BEGIN IMMEDIATE` |
| Production server | waitress (included in `requirements.txt`). Designed to run on one server (the database is a single file; it is not built for running across several servers) |
| Sign-up | `open_registration=True` by default (after the admin registers, anyone can sign up). Set it to `False` to close sign-up |
| Encrypted database | **None** (no E2EE; app data is stored as is) |

### Server secret (`secret.key`)

| Item | Details |
|---|---|
| Location | Inside `data_dir` (for sample 1, `data/secret.key` next to `app.py`). Created on first start (not created if the app sets `app.secret_key` itself) |
| Contents | 32 random bytes (`secrets.token_hex(32)`, 64 hex characters). Created with permission 600 (the `data` folder with 700). Only one process can create it, even if several start at once (`O_EXCL`) |
| Change detection | Only a check value derived from the key (`HMAC-SHA256(secret.key, "pkvault2-key-check")`) is stored in the database and compared on every start. If it differs, `secret:changed` is written to the auth log, and before setup the setup code is regenerated. The key itself is never stored in the database |
| Uses | Cookie signing, and the base of per-purpose keys: `subkey(purpose) = HMAC-SHA256(secret.key, purpose name)` (purposes: `uid-lookup`, `uid-enc`, `recovery`, `pow`) |
| If lost or replaced | Everyone is signed out and the old user IDs and recovery keys stop working (passkeys keep working). An unreadable user ID is replaced with a new one when the user opens the account dialog (or the admin opens the admin page); the unusable recovery key is cleared and the user is asked to create a new one. Back it up separately from the database |

### Passkeys (WebAuthn)

| Item | Details |
|---|---|
| Registration | `residentKey: required` (sign-in without typing a name), `userVerification: required` (biometrics or PIN), attestation `none`. A user's registered passkeys are listed in `excludeCredentials` to prevent duplicates |
| User handle (user.id) | 32 random bytes per user (unrelated to the name or user ID). Checked against the returned `userHandle` at sign-in |
| RP ID | Only the `rp_id` domain when set; only `localhost` when not. IP addresses never work. The origin (`https://rp_id`) is verified too |
| Challenges | Kept in the cookie, valid for 5 minutes (`CHALLENGE_TTL = 300` s). Removed when used and also recorded in the `used_challenges` table (replays are refused, even with an old copy of the cookie) |
| Signature counter | For authenticators that count, a counter that does not increase is refused (verified by the library) |
| Hardware security keys | A key is treated as hardware when it is "USB / NFC etc., neither QR (hybrid) nor built-in (internal)". Two are required: the first is `pending=1` (cannot sign in or re-authenticate); the second sets both to `pending=0`. At sign-up, setup and recovery one key is allowed |

### Setup code (first admin)

| Item | Details |
|---|---|
| Generation | 12 characters generated by the server (32 symbols without the look-alikes 0, O, 1, I → 60 bits). Created only while there is no admin |
| Storage | Plain text in `data/setup-code.txt` (permission 600). The database holds only `HMAC-SHA256(secret.key, "pkvault2-setup:" + code)` |
| Check | Case, `-` and spaces do not matter. Constant-time comparison (`hmac.compare_digest`) |
| Rate limit | At most 10 failures per network per 10 minutes (counted together with sign-in failures) |
| After use | The file and the stored value are deleted when the admin registers, and the endpoint returns the same 404 as a nonexistent path. It is checked while holding the write lock, so only one person can become admin even if two try at once |

### User ID

| Item | Details |
|---|---|
| Generation | 12 characters generated by the server (same 32 symbols → 60 bits), shown as `XXXX-XXXX-XXXX`. Assigned after checking it is unique |
| Storage | For lookup: `HMAC-SHA256(subkey("uid-lookup"), user ID)` (deterministic, used to search). For display: AES-256-GCM (key `subkey("uid-enc")`, 12-byte nonce, AAD `"uid"`). The plain value is not stored |
| UI | Masked in the account dialog until the eye button is pressed. Shown on the admin page |

### Recovery key

| Item | Details |
|---|---|
| Generation | **Generated in the browser**: 24 characters. Each of 24 bytes from `crypto.getRandomValues` is reduced modulo 32 to one of 32 symbols (256 is divisible by 32, so there is no bias) → **120 bits**. Shown as `XXXX-XXXX-XXXX-XXXX-XXXX-XXXX` |
| Sent to the server | Never the recovery key itself. Only a verifier computed in the browser: `HKDF-SHA256(input = the recovery key (uppercase alphanumerics only), salt = "pkvault2", info = "recovery/auth", 32 bytes)` as 64 hex characters |
| Stored on the server | `recovery_hash = HMAC-SHA256(subkey("recovery"), salt + ":" + verifier)`, plus a **random per-user salt** (16 bytes, renewed every time the recovery key is replaced) and the creation time. Without the server secret, a leaked database cannot even be used to test guesses |
| Check | Constant-time comparison. The same computation runs even when the user ID does not exist (so timing does not reveal whether it exists) |
| Proof of work | Before recovery, the browser solves a puzzle: find a nonce such that `SHA-256(token + ":" + nonce)` starts with at least 16 zero bits (usually 1–2 s). The token is signed by the server (`HMAC-SHA256(subkey("pow"), …)`), valid for 10 minutes and single-use. With 50+ failures in the last hour it gets 3 bits harder, with 200+ it gets 5 bits harder |
| Rate limits | Failures: 5 per network per 15 minutes and 20 per day; 5 per user ID per hour (that ID's recovery is then paused for an hour); over 500 per hour overall pauses recovery entirely (503) |
| Recovery mode | On success, a separate 15-minute session (`scope='recovery'`) is issued. It can only enroll a new passkey (`/api/recovery/*`); it is not a normal sign-in |
| After recovery | The new passkey comes with a verifier for a new recovery key (the old code stops working). All of the user's other sessions are deleted (other devices are signed out). A pending account deletion is cancelled |
| Regenerating | From the account dialog. Requires a passkey check within the last 10 minutes |

### Sessions and cookies

**Token ("tally") design:** the cookie holds only a random token; the server keeps a fingerprint of it in a table and checks it on every request.
Unlike a design that relies on a signed cookie alone, any single device's session can be revoked from the server at any time.

| Item | Details |
|---|---|
| Cookie | Named `pkv_session`. `HttpOnly`, `SameSite=Lax`, `Secure` when `rp_id` is set. Contents are a Flask signed cookie (itsdangerous, **HMAC-SHA256**, keyed by `secret.key`). Signed, not encrypted |
| Cookie contents | `sid` (the token: `secrets.token_urlsafe(32)`, 32 random bytes), `auth_at` (time of the last passkey check), `t` (time of the last extension), `ttl` (days to stay signed in), `chal` (a pending challenge) |
| Server table (`sessions`) | `id = SHA-256("pkvault2-session:" + token)` (the token itself is not stored), `user_id`, the passkey used, `scope` (`full` / `recovery`), creation time, last-used time, user agent (up to 200 characters) |
| Valid when | The fingerprint is in the table, the user is not suspended, the passkey used still exists and is not pending, and both limits below are met |
| Limit 1: idle days | Chosen by the user (**every time / 1 / 7 / 30 days, default 1 day**). Expires that many days after last use. "Every time" uses a browser-session cookie (no `Expires`) and still expires after 1 idle day |
| Limit 2: days since sign-in | Even with continuous use, a session ends 90 days after sign-in (`session_max_days`) |
| Extension | Every use extends it. The last-used time is written at most once a minute, and the cookie is re-issued at that time (extending its expiry on the device). If the period is changed on another device, the cookie is adjusted the next time it is used |
| Changing the period | Shortening is always allowed. **Extending requires a passkey check within the last 10 minutes** |
| Recent check | Adding/removing passkeys, extending the period, regenerating the recovery key, signing out devices, deleting the account and admin actions require `auth_at` within 10 minutes (`reauth_seconds = 600`). Otherwise the API returns 403 `reauth`, and the page re-checks with a passkey and retries. Only the user's own passkeys are accepted for the check |
| Sign-in | The old cookie is discarded and a new one is created (session-fixation defense); the old token's row is deleted too |
| Revocation | Sign-out deletes that session. Deleting a passkey deletes sessions signed in with it. Signing out one device / all other devices deletes those sessions. Suspension, account deletion and recovery delete all of the user's sessions |
| Cleanup | Sessions older than 90 days are deleted on start, hourly and at every sign-in |

### Write protection (CSRF etc.)

| Item | Details |
|---|---|
| Request source | State-changing requests (non-GET) are accepted only if `Sec-Fetch-Site`, when present, is `same-origin` or `none`, and `Origin`, when present, has the same host as the request's `Host` |
| Body | Requests with a body under `/api/` must be JSON (form posts get 415) |
| Host check | With `rp_id` set, requests for any host other than that domain and localhost (`127.0.0.1`, `::1`) get 404 |
| Headers | A CSP on pages (`default-src 'self'`, `frame-ancestors 'none'`, `object-src 'none'`, …); `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `X-Frame-Options: DENY`, `Cross-Origin-Opener-Policy: same-origin` on everything; `Cache-Control: no-store` on pages and APIs |
| Body size | Up to 1 MB (unless the app changes it) |

### Authentication log (`auth_log`)

| Item | Details |
|---|---|
| Events | `login`, `register`, `setup`, failures (`fail`, `fail:recover`, `fail:recover:id`), `recovery:start` / `done` / `regen`, `passkey:add` / `add:pending` / `delete`, `device:logout`, `logout-others`, `withdraw` / `withdraw:cancel`, `account:rename`, `admin:ban` / `unban` / `delete`, `uid:reassign` (an unreadable user ID was replaced), `secret:changed` (the server secret was replaced), `purge:<count>` |
| Columns | Time, event, user number (when known), **client network**, browser User-Agent (up to 200 characters) |
| Client network | The full address for IPv4; the /64 prefix for IPv6 (the unit assigned to one subscriber). With `client_ip_header` set, that header's value is used. Per-user-ID failures store `uid:` plus the first 16 characters of the lookup hash instead of an IP |
| Retention | **Up to 400 days.** Entries older than 400 days are deleted on start and hourly |
| Purpose | Counting rate limits. The user's own "sign-in log" (`GET /api/account/log`: the user's events plus failed recovery attempts on their user ID, without the attempt's network or device; latest 100). The admin's per-user log (`GET /api/admin/users/<id>/log`: the same as the user's own log plus suspend / resume; latest 200; admin actions never show the admin's network or device). The admin's "site-wide log" (`GET /api/admin/log`: latest 200 events not tied to any user plus 24-hour counts; `uid:` values are hidden) |

IP addresses can be personal data. If you publish a service, state in your privacy policy that they are recorded and kept for up to 400 days.

### Data lifetime

| Item | Details |
|---|---|
| User numbers | `AUTOINCREMENT`. Numbers of deleted users are never reused |
| Account deletion | `delete_after` is set to 30 days later and all sessions are deleted. Signing in (or recovering) before then cancels it. After the deadline the account is erased with its passkeys and sessions on start and hourly (`ON DELETE CASCADE`; give your app's tables the same clause and their data goes too) |
| Deletion by the admin | Immediate and complete (passkeys and sessions included) |
| Used challenges and proofs of work | Deleted after 1 day (on start and hourly) |
| Rate limits | Sign-in and setup failures: 10 per network per 10 minutes. Sign-ups: 3 per network per hour, 30 overall per hour |

### Defaults (`pkvault2/config.py`)

| Setting | Default | Meaning |
|---|---|---|
| `app_name` | `"My App"` | Name shown in the passkey prompt |
| `rp_id` | `None` | Production domain; `None` means localhost only |
| `data_dir` / `db_name` | `"data"` / `"pkvault2.db"` | Where the database, secret and setup code live |
| `open_registration` | `True` | Anyone can sign up after the admin |
| `name_max` | `20` | Maximum user-name length |
| `register_net_hour` / `register_global_hour` | `3` / `30` | Sign-up limits per hour |
| `session_choices` / `session_default` | `(0, 1, 7, 30)` / `1` | Days-to-stay-signed-in choices and default (0 = every time) |
| `session_max_days` / `every_time_idle_days` | `90` / `1` | Limit since sign-in / idle limit for "every time" |
| `reauth_seconds` | `600` | How long a passkey check counts as recent |
| `withdraw_days` | `30` | Days from account deletion to erasure |
| `recovery_ttl` | `900` | Recovery mode length in seconds |
| `pow_bits` | `16` | Base proof-of-work difficulty (bits) |
| `recover_net_15min` / `recover_net_day` / `recover_account_hour` / `recover_global_hour` | `5` / `20` / `5` / `500` | Recovery failure limits |
| `fail_10min` | `10` | Sign-in / setup failure limit (per network per 10 minutes) |
| `client_ip_header` | `None` | Client-address header added by a relay (e.g. `CF-Connecting-IP`) |
| `open_paths` / `open_prefixes` | the sign-in page and its assets | Paths that open without signing in |

## What it protects / what it does not

Protects against

- Password leaks, reuse and phishing: there are no passwords, and passkeys are bound to the domain.
- Leaking or guessing the setup code: only an HMAC keyed with the server secret is stored; the file and the endpoint disappear after setup; only one person can become admin even if two try at once.
- Leaking the recovery key: the browser sends only a value derived from it, and the server stores a salted HMAC of that. A database leak does not reveal recovery keys.
- Guessing recovery keys: proof of work (1–2 s in the browser), rate limits per network, per user ID and overall; the key has 120 bits.
- Abusing recovery: recovery mode lasts 15 minutes and only allows enrolling a new passkey; afterwards the recovery key is replaced and all other devices are signed out.
- Recovery-key scams: the UI states that the operator never asks for the recovery key and that it is typed only on the recovery page. The admin has no way to add someone's passkey or regenerate their recovery key.
- Noticing attacks: failed recovery attempts on a user ID appear in that user's sign-in log; the admin sees recoveries, failures and 24-hour counts.
- Impersonating another account: re-authentication accepts only the user's own passkeys; passkey and device operations affect only the user's own items.
- Stolen cookies and lost phones: the cookie holds only a random token checked on the server; sessions expire after the chosen period; any device can be signed out from the device list (after a passkey check).
- Replayed or cross-site responses: challenges are single-use; origin and RP ID are verified.
- Mass sign-ups: at most 3 per network per hour (30 overall).
- CSRF and clickjacking: cross-site requests are refused and a CSP (`frame-ancestors 'none'`, …) is sent.

Does not protect against

- Anyone who can read the server's files: they can become the first admin. Register right after starting it.
- Someone who knows both the user ID and the recovery key: they can enroll a passkey (if the log shows this, regenerate the recovery key and remove unknown passkeys).
- Recovery does not remove the old passkeys automatically (a lost device may turn up). If one may have been stolen, remove it in the account dialog.
- Losing both every passkey and the recovery key: the account cannot be recovered. The admin can delete it but cannot add a passkey to it.
- A compromised server, or tampering with the scripts it serves (see "Protecting the server" for prevention and what to do).
- A compromised device (someone who can unlock it, malware) or a compromised account at the passkey provider.
- Encryption of your app's data (E2EE): V2 has none. Data your app stores can be read by anyone who can read the server's database (the operator, or whoever obtains a leaked database). If you keep data that must stay private, use V1 or add your own encryption.
- A wrong relay setting: setting `BEHIND_CLOUDFLARE` (`client_ip_header`) without a relay lets the client address be spoofed; not setting it behind a relay makes everyone look like one client, so rate limits hit everyone at once.

## Tests

```bash
python tests/test_server.py      # kit tests; on Windows set PYTHONIOENCODING=utf-8
python tests/test_example.py     # sample 2 (memo pad) tests
python tests/dev_server.py       # screen check with a software passkey (http://localhost:5201, data in a temp folder)
```

(If you created `.venv`, read `python` as `.venv\Scripts\python`, or `.venv/bin/python` on macOS / Linux.)

## License and a request

MIT License ([LICENSE](LICENSE)). The copyright is held by the author, **Yu-muimi** (not waived).

**You may** (no need to ask)

- use, modify and redistribute it;
- use it commercially, including in paid services and products.

**Condition**

- Keep the copyright notice and permission notice from [LICENSE](LICENSE) in copies and modified versions (all or substantial portions of the source). This is the MIT License condition.

**No responsibility**

- This is a development component. The author is not responsible for how it behaves, its security, data loss, or any damage from using it (as the MIT License's "no warranty" states).
- Adapt it to your environment (domain, proxy, backups, terms of service, laws, …) and verify it yourself before use.

**A request**

- Please do not present this component (passkey-vault-kit-V2) itself as something you made.
- Apps and services you build with it are yours. This request does not apply to them, and you do not need to show the component's name or author in your service.
- If you publish a modified version of the component, it would be appreciated if you mention that it is based on passkey-vault-kit-V2 by Yu-muimi.

The icon font in `pkvault2/web/vendor/fontawesome` is Font Awesome Free (see `LICENSE.txt` in that folder).
Please report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

---

<sub>developed by Yu-muimi</sub>
