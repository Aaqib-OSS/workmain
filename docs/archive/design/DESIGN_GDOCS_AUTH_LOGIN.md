# `gdocs auth` login flow — Design Study

**Status:** Shipped

**Kind:** Design study

**Author:** Spanner

**Date:** 20261201

**Read at:** `b66a323`

**Originating item:** Issue #317

---

## 1. Purpose

`workmain gdocs auth` cannot obtain a token: its login calls `InstalledAppFlow.run_console()`, which the pinned `google-auth-oauthlib` does not have. This study re-checks the issue's claims against source and the library, chooses the login flow that replaces `run_console` on WSL without WorkmAIn launching a browser, and asks whether this issue splits the credential load from the login in `auth.py` or leaves that split to #207. It is asked now because #317 blocks #207, and #207's design study re-reads `auth.py` once #317 lands.

## 2. Scope of the read

- **Source the work changes:** `workmain/integrations/gdrive/auth.py`, `workmain/cli/commands/gdocs.py` (`gdocs_auth`, `_require_auth`, `_get_client`), `requirements.txt`.
- **Callers:** `git grep -n -E 'run_console|run_local_server|get_credentials|InstalledAppFlow|is_authenticated|gdrive\.auth|gdrive import auth'` over `workmain tests automation scripts docs/standards docs/ARCHITECTURE.md .claude CLAUDE.md`, and `git grep -n -E 'get_service|_require_auth|_get_client|gdocs|GDriveClient\('` over `workmain/`. The EOD's Drive step, `workmain/workflows/eod_workflow.py` `_run_gdocs_step`, reaches the login through a subprocess.
- **Live text that describes the flow:** `git grep -n -i -E 'run_console|copy-paste URL|authorization code|gdocs auth'` outside `docs/archive/` and `CHANGELOG.md`. Only `eod_workflow.py:1225`, which names the command, was found. No man page describes the flow.
- **Checks:** `git grep -l -E 'requirements\.txt|gdrive|gdocs'` over `automation .github .githooks`. Only `.github/workflows/tests.yml` matched, and it only installs `requirements.txt`, so a change to `auth.py` or `gdocs.py` reaches no check of its own.
- **Issues by file** (`docs/standards/1-workflow.md` §1.3), excluding #317:
  - `workmain/integrations/gdrive/auth.py`: #61, #207
  - `workmain/cli/commands/gdocs.py`: #207, #318 (`parked`), #115
  - `requirements.txt`: #173, #107, #108, #128, #100, #124
  - `tests/test_gdrive.py`: #230, #292, #207
- **The library:** the installed `google_auth_oauthlib/flow.py` (1.2.0), Google's OOB migration guide and its native-app OAuth guide.
- **The local environment:** `~/.workmain/integrations/gdrive/` (file modes, plus the key names and non-secret fields of `credentials.json` and `token.json`; no secret was read out), `/etc/wsl.conf`, `.wslconfig` under `/mnt/c/Users/*/`, `wslinfo --networking-mode`.
- **Left out:** #207's design study, beyond its F5, F6 and Q3, which it records at `6b34481` on `feature/issue-207-gdocs-service`.

## 3. Findings

| # | Finding | Evidence (file:line, symbol) |
| --- | --- | --- |
| F1 | **The login calls a method the library does not have.** `get_credentials` runs `flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_PATH), SCOPES)` then `creds = flow.run_console()` whenever there is no token, or the token is not valid and cannot be refreshed. The installed 1.2.0 exposes `authorization_url`, `authorized_session`, `credentials`, `fetch_token`, `from_client_config`, `from_client_secrets_file`, `redirect_uri` and `run_local_server`. It has no `run_console`. The issue's claim holds. | `auth.py:58-65` `get_credentials`; *Probe*: `dir(InstalledAppFlow)` under `.venv`, `pip show google-auth-oauthlib` → `1.2.0` |
| F2 | **Google retired the copy-paste flow `run_console` used.** The OOB migration guide: "**February 28, 2022** - new OAuth usage blocked for the OOB flow" and "**January 31, 2023** - all existing clients are blocked (including exempted clients)". For a desktop client: "you should migrate to using the loopback IP address (`localhost` or `127.0.0.1`) flow". The native-app guide headed the copy-paste option "Manual copy/paste (Deprecated)", and says it is "no longer supported". So pinning an older library to restore `run_console` cannot work: Google refuses the flow it ran. *Unverified:* the library release that removed `run_console`. The changelog URL returned 404, and a commit search found no removal commit. The installed version settles the defect either way (F1). | developers.google.com/identity/protocols/oauth2/resources/oob-migration, "Key compliance dates", "Desktop client"; developers.google.com/identity/protocols/oauth2/native-app, "Loopback IP address", "Manual copy/paste (Deprecated)" |
| F3 | **The OAuth client is a Desktop (installed) client registered for loopback.** `credentials.json` has one top-level key, `installed`, and its `redirect_uris` is `['http://localhost']`. A loopback flow therefore needs no change to the Google Cloud registration. Ray confirmed 20261201 that WorkmAIn is an authorized app on his Google account. | `~/.workmain/integrations/gdrive/credentials.json` key names and `redirect_uris` |
| F4 | **The library's replacement is `run_local_server`, and it can run without launching a browser.** Its signature is `run_local_server(host='localhost', bind_addr=None, port=8080, authorization_prompt_message=…, success_message=…, open_browser=True, redirect_uri_trailing_slash=True, timeout_seconds=None, token_audience=None, browser=None, **kwargs)`. With `open_browser=False` it never calls `webbrowser`, and prints `authorization_prompt_message.format(url=auth_url)`. It binds `host:port` with `allow_reuse_address = False`, so a port in use fails at once. It serves one request (`handle_request()`), and with `timeout_seconds=None` it waits for it without limit. The redirect URI is `http://localhost:<port>/`. | `.venv/.../google_auth_oauthlib/flow.py:371-462` `InstalledAppFlow.run_local_server` |
| F5 | **On this machine, a loopback listener in WSL can be reached from the Windows browser, but only on the defaults.** `wslinfo --networking-mode` reports `nat`. No `.wslconfig` exists under `/mnt/c/Users/*/`, so `localhostForwarding` is at its default, which is on. `/etc/wsl.conf` sets no networking. A browser on Windows opening `http://localhost:<port>/` therefore reaches a server bound to `localhost` in WSL. Ray verified this live 20261201: a Windows browser reached `python3 -m http.server 8765 --bind 127.0.0.1` running in WSL. The OAuth redirect itself is still checked by the issue's first criterion, Ray's live run. | `wslinfo --networking-mode`; `/etc/wsl.conf`; no `.wslconfig`; Ray, 20261201 |
| F6 | **The login sits inside the load every upload calls.** `_require_auth` calls `get_credentials()` before `upload notes`, `report`, `clockify` and `all`, and `_get_client` calls `get_service()`, which calls `get_credentials()`. With no usable token, the upload today reaches `run_console`, which raises `AttributeError` at once and exits 1. Swapping the call for `run_local_server` alone would make the same upload start a login instead. | `gdocs.py:106-119` `_require_auth`, `122-128` `_get_client`; `auth.py:75-86` `get_service` |
| F7 | **The EOD's Drive step would hang for 30 minutes on that path.** `_run_gdocs_step` runs `workmain gdocs upload all` through `run_workmain(cmd_args, timeout=TIMEOUT_INTERACTIVE, capture=not _is_interactive())`, and `TIMEOUT_INTERACTIVE = 1800`. When the EOD is not interactive, which is the Slack-driven run, output is captured, so the printed login URL never reaches anyone. The subprocess waits on the listener until the 1800-second timeout kills it. Today the same path fails in under a second (F6). | `eod_workflow.py:1185-1236` `_run_gdocs_step`; `self_invoke.py:41` `TIMEOUT_INTERACTIVE` |
| F8 | **`gdocs auth` decides "already authenticated" from the token file's own expiry.** Without `--reauth`, it returns early when `is_authenticated()` is true, which is `creds.valid`, read from `token.json` with no refresh. The token on disk has `expiry` `2027-03-11T23:00:37Z`, months past its 17 November write, though a Google access token lasts an hour. So `gdocs auth` without `--reauth` reports "Already authenticated" whatever state the token is in at Google. How that expiry was written is unknown: the token was obtained outside WorkmAIn (issue body, Found). This issue's criteria use `--reauth`, so F8 does not block them. | `gdocs.py:213-218` `gdocs_auth`; `auth.py:89-105` `is_authenticated`; `token.json` `expiry`, file mtime |
| F9 | **A refused refresh escapes uncaught.** `creds.refresh(Request())` raises `google.auth.exceptions.RefreshError` when Google refuses the refresh token, and nothing catches it. That is #61, which #207 folds in under its Q3 (answered 20261201). | `auth.py:58-59`; issue #61; #207 design study Q3 |
| F10 | **Text that describes the old flow:** the `auth.py` module docstring ("WSL-safe: uses run_console() (copy-paste URL + code) — no browser spawn."), the `get_credentials` docstring and inline comment, the `gdocs auth` help ("Uses a WSL-safe console flow (copy-paste URL + auth code — no browser spawn).") and its console message ("A URL will be printed. Open it in your browser, sign in, then paste the authorization code below."). Also the `_require_auth` docstring, which says `get_credentials` "Only raises if interactive login is required", while it starts the login instead (#207 F5). | `auth.py:1-8`, `31-43`, `61`; `gdocs.py:106-111`, `198-216`, `221` |
| F11 | **No test covers `auth.py`.** `tests/test_gdrive.py` patches `is_authenticated`, `_require_auth` and `_get_client` at the CLI, and no test imports `get_credentials`, `get_service` or `InstalledAppFlow`. | `git grep` per §2; `tests/test_gdrive.py:225-294` |
| F12 | **`requirements.txt` needs no change.** 1.2.0 provides `run_local_server` (F4). Bringing pins current is #128's work. The issue names the file as a place to look, not as something to change. | `requirements.txt:20`; F4; issue #128 |
| F13 | **Issues by file, read against this work.** #61 and #207 are covered under Q2. #318 (`parked`: `--force` adds a second Drive copy) is upload behaviour, unrelated to login, so it stays parked; it is not an open question. #115 is the EOD's child-command approvals. The `requirements.txt` issues concern other pins or the dependency process, and #230 and #292 concern other tests. None of them touches the login. | §2 searches |

## 4. Governing rules and options

**Governing rules.**

- `docs/ARCHITECTURE.md` §2, Capabilities: `workmain/integrations/gdrive/` owns authentication and calls. The login stays in `auth.py`, and `workmain/cli/commands/gdocs.py` parses, calls and renders (§2, Surfaces).
- `docs/standards/3-code.md` §3.8: use the mechanism a library provides before writing your own. The library is `google-auth-oauthlib`, which the project already pins.
- `docs/standards/2-git.md` §2.2: a `hotfix/*` fixes one defect with one root cause. Ray chose `hotfix/*` 20261201.
- Ray, 20261201: the login runs on WSL without WorkmAIn launching a browser.

**Dropped.** Pinning an older library to restore `run_console` is defeated by F2, because Google refuses the flow. Google's device-code flow is dropped because it needs a new OAuth client of a different type, plus a protocol this library does not implement, which §3.8 and the existing registration (F3) both rule out.

### Option A — loopback listener, `run_local_server(open_browser=False)`

- **Approach:** the login calls `flow.run_local_server(open_browser=False, port=0, timeout_seconds=<n>, authorization_prompt_message=…)`. `port=0` lets the OS pick a free port. WorkmAIn prints the URL, Ray opens it in his Windows browser, signs in, and Google redirects to `http://localhost:<port>/`, where WSL's localhost forwarding delivers the code (F5). The token is written with mode 600, as today.
- **Pros:** one library call, the flow Google recommends for desktop clients (F2), no change to the OAuth registration (F3), and nothing for Ray to copy back.
- **Cons:** it depends on WSL localhost forwarding staying on. A `.wslconfig` change to mirrored networking or `localhostForwarding=false` would break it, though the library would still time out cleanly. The listener needs `timeout_seconds` set, or a login nobody completes waits forever (F4).

### Option B — loopback redirect, address bar pasted back

- **Approach:** the login sets `flow.redirect_uri = "http://localhost"`, prints `flow.authorization_url(...)`, and reads the full URL the browser ends on, which is `http://localhost/?code=…`. Ray pastes it from the address bar after the page fails to load. It then calls `flow.fetch_token(authorization_response=…)`. No listener runs.
- **Pros:** it works whatever WSL's networking mode is, and it is closest to the copy-paste experience `gdocs auth` used to promise.
- **Cons:** it uses library primitives in a sequence the library does not offer as one call, so it is partly hand-written (§3.8 asks for a Decision Log entry). Google's guide says of loopback that "your application must be listening on the local web server", so reading the code off a failed page is outside the documented use and may stop working without notice. Ray has to paste a long URL back.

**Recommendation:** Option A. It is the library's own call (§3.8) and Google's documented flow for this client type (F2, F3), and this machine's WSL defaults make it reachable (F5). Option B is the fallback if Ray's live run shows the redirect does not reach WSL. Q1 asks how the current token was obtained, because that may already show which one works here.

## 5. Open questions

| Q | Question | Answer |
| --- | --- | --- |
| Q1 | The token on disk was obtained outside WorkmAIn, through the WSL command line (issue body, Found), and Ray says the earlier login ran from the CLI without a browser. Which mechanism was it: a loopback listener the Windows browser reached (Option A), a redirect URL pasted back (Option B), or another tool, such as `gcloud` or a script? That shows which flow is already proven on this machine, and may explain F8's expiry. | Answered 20261201 (Ray): the token on disk was obtained outside WorkmAIn by the loopback redirect, with the URL pasted back from the address bar, which is Option B's mechanism. That proves B works here, but it does not choose the flow. Ray also verified A's dependency live (F5). Flow decided: Option A, `run_local_server(open_browser=False, port=0, timeout_seconds=<n>)`, and the spec states the timeout value. Option B stays the fallback if the live `--reauth` run (the issue's first criterion) shows the redirect does not reach WSL. |
| Q2 | Today an upload with no usable token fails at once. Once `run_console` is replaced, the same upload starts a login, and the non-interactive EOD's Drive step waits on it for 1800 seconds with the URL hidden (F6, F7). This is real at `b66a323`, and the issue asks it (Fix in mind). Options: **(a)** split here. `get_credentials` loads and refreshes but never logs in, and raises `GDriveAuthError` where a login is needed. A new `login()` in `auth.py`, called only by `gdocs auth`, runs the flow and writes the token. `RefreshError` handling (F9, #61) stays with #207. This fixes the one root cause without opening the hang, so it is still one `hotfix/*` concern. **(b)** Swap the call only, set `timeout_seconds`, and leave the split to #207: an upload with no token then waits that long before failing, until #207 ships. **(c)** Swap the call only, with no timeout: the EOD hang lasts the full 1800 seconds. Recommended: (a). #207 needs the same split (its F5 and Q3), and (b) and (c) ship a regression to fix it later. | Answered 20261201 (Ray): (a), split here. `get_credentials` loads and refreshes but never logs in, and raises `GDriveAuthError` where a login is needed. A new `login()` in `auth.py`, called only by `gdocs auth`, runs the flow and writes the token with mode 600. `RefreshError` handling (#61) stays with #207. #207's design study records that the split has moved to #317, so its Q3 shrinks to `RefreshError`, the exit-3 mapping and F7. |
| Q3 | F8: `gdocs auth` without `--reauth` trusts the token file's own expiry. Under Q2 (a), it could instead decide "already authenticated" by the new non-interactive load, which refreshes. #207 already plans that change for `gdocs status` (its Q3, F7). Change `gdocs auth`'s check here, or leave it to #207? Recommended: leave it to #207. The issue's criteria use `--reauth`, and #207 owns the definition of "authenticated" for both commands. | Answered 20261201 (Ray): leave it to #207, which owns what "authenticated" means for both `gdocs auth` and `gdocs status`. |

## 6. Disposition

- Promoted to: `../specs/GDOCS_AUTH_LOGIN_SPEC.md`
- Superseded by:
