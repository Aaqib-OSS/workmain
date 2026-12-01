# `gdocs auth` login flow — Spec

**Status:** Draft

**Author:** Spanner

**Date:** 20261201

**Read at:** `6266f4f`

**Branch:** `hotfix/issue-317-gdocs-auth-login` (base: `main`, `docs/standards/2-git.md` §2.1)

**Target release:** v1.64.1

**Originating item:** Issue #317

**Design study:** `../design/DESIGN_GDOCS_AUTH_LOGIN.md`

---

## Decision Log

| Date | Source | Decision or finding | Resolution |
| --- | --- | --- | --- |
| 20261201 | Ray | Branch type `hotfix/*`: one defect in released behaviour with one root cause. | Accepted |
| 20261201 | Ray | Design study Q1: the token on disk came from the loopback redirect, with the URL pasted back from the address bar. The flow is Option A, `run_local_server(open_browser=False, port=0, timeout_seconds=<n>)`, with the timeout stated here. Option B, the address bar pasted back, stays the fallback if AC1.1 shows the redirect does not reach WSL. | Accepted. DR3, DR4 |
| 20261201 | Ray | Design study Q2 (a): split here. `get_credentials` loads and refreshes but never logs in, and a new `login()`, called only by `gdocs auth`, runs the flow and writes the token with mode 600. `RefreshError` (#61) stays with #207. | Accepted. DR1, DR2, DR6 |
| 20261201 | Ray | Design study Q3: `gdocs auth`'s "already authenticated" check, `is_authenticated()`, stays as it is. #207 owns what "authenticated" means. | Accepted. DR6 |
| 20261201 | Ray | Caliper's finding 1, option (d): `gdocs auth` adds no decision of its own (DR7). Accepted consequence: Google access tokens last an hour, so until #207 redefines "authenticated", `gdocs auth` without `--reauth` asks for a sign-in whenever the last refresh is more than an hour old. Uploads still refresh silently through `get_credentials`. | Accepted. DR7 |
| 20261201 | Ray | The token write-then-`chmod` is fixed here. One write helper, used by both `login()` and the refresh path, creates the file at mode 600 instead of narrowing it after the write. | Accepted. DR5, AC2.1, AC2.6 |
| 20261201 | Spanner | The login waits `LOGIN_TIMEOUT_SECONDS = 300`. Five minutes covers opening the URL, signing in and approving. It also bounds a login nobody completes, which `timeout_seconds=None` would leave waiting forever (design study F4). | Accepted. DR4 |
| 20261201 | Spanner | In the pinned 1.2.0, a `run_local_server` timeout surfaces as `AttributeError: 'NoneType' object has no attribute 'replace'`: `handle_request()` returns with no request, and `wsgi_app.last_request_uri.replace(...)` runs on `None` (`flow.py:450-454`, probed at the Read-at commit). `login()` converts an `AttributeError` raised by that one call into `GDriveAuthError`. It is the library's only timeout signal in this version. AC2.2 runs the real class, so a later library that signals differently fails that test rather than passing silently. | Accepted. DR4 |
| 20261201 | Spanner | `gdocs auth` without `--reauth`, when the token is not valid, first tries the non-interactive load, which refreshes. It logs in only when that load raises `GDriveAuthError`. Today the same case refreshes silently inside `get_credentials`. This keeps that behaviour, so a refreshable token does not force a sign-in. | **Not taken**: Ray ruled (d) on Caliper's finding 1, 20261201. `gdocs auth` adds no decision of its own, so DR7 has no refresh-first branch. |
| 20261201 | Spanner | §3.8: the flow is the library's own `InstalledAppFlow.run_local_server`. No hand-written mechanism is added. | Accepted. DR3 |
| 20261201 | Spanner | The issue's second criterion names its test "at `workmain/integrations/gdrive/auth.py`". Tests live in `tests/` (§7), so AC2.1 restates it at `tests/test_gdrive.py`. The issue body needs the edit, made at close-out (§1.2). | Accepted. AC2.1 |
| 20261201 | Caliper | 5, Design gap, blocking: DR7 adds new decision logic to `gdocs_auth`, which hasn't been converted to a service: try `get_credentials()` first, then fall back to `login()`. The step keeps `console.print`, and the code calls the capability directly. `docs/ARCHITECTURE.md` §3 (Unconverted commands, #198) says "new behaviour in an unconverted one, goes through a service and the renderer." The spec's Out of scope defers the conversion to #207, but no Ray ruling covers this. Cost of a wrong choice: either the decision gets copied into the surface that #207 has to undo, or a service lands in a hotfix ahead of #207's design. Options: **(a)** Ray rules an exception for this hotfix, recorded in the Decision Log with a citation of the §3 entry, and #207 moves the branch into its service. Pro: smallest change, and #207 already owns the conversion. Con: the exception goes against the map's text. **(b)** Put "load, else log in" in `auth.py` as `ensure_credentials()`. Pro: no new logic in the surface. Con: a capability now decides when an interactive login runs. **(c)** Add a gdrive service now. Con: this is #207's scope inside a hotfix. Recommended: (a). | Accepted: Ray ruled 20261201 for option (d), Spanner's, which Caliper did not list. `gdocs auth` keeps its early return and otherwise calls `login()` where it calls `get_service()` today, then `get_service()` and `ensure_period_structure`. No new decision goes into the command, so no §3 exception is needed. Caliper's (a) is not taken; (b) and (c) were dropped: (b) has a capability decide when an interactive login runs, and (c) is #207's scope in a hotfix (§2.2). DR7 |
| 20261201 | Caliper | 2/4, Spec defect, blocking: AC2.8's patch list names only `login`, `get_credentials` and `GDriveClient`, all patched at `workmain.cli.commands.gdocs`. DR7 then calls `get_service()`, which calls `auth.get_credentials`, a separate binding that isn't patched (`auth.py:85`). Path 2 (no token, `login` mocked so nothing is written) therefore raises `GDriveAuthError` and exits 1, but the AC asserts exit 0. Path 3 (an expired, refreshable token seeded under `tmp_path`) runs the real `creds.refresh(Request())` against Google, which the §5 preamble forbids. Path 1 works only if a valid-shaped token is seeded, and the spec doesn't say so. Fix: add `get_service` to AC2.8's patch list. | Accepted. AC2.8 patches `is_authenticated`, `login`, `get_service` and `GDriveClient` at `workmain.cli.commands.gdocs`, so no token is read and no refresh reaches Google. The refreshable-token path is gone under DR7. |
| 20261201 | Caliper | 2, Spec defect, blocking: DR1 says `get_credentials` raises `GDriveAuthError` "in every other case where it cannot return valid credentials". DR6 then lets `RefreshError` propagate, which contradicts that. DR1 also says nothing about an unreadable `token.json`. Today that raises `ValueError` from `Credentials.from_authorized_user_file`: google-auth 2.56.0's `from_authorized_user_info` requires the keys `refresh_token`, `client_id` and `client_secret`. That also decides AC2.5's "expired with no refresh token" case. The seeded token must carry `"refresh_token": null`. If the key is left out, the test gets `ValueError`, not `GDriveAuthError`. Fix: state DR1's cases exactly (malformed token: convert it or let it propagate), and state the seeded token's shape in AC2.5. | Accepted. DR1 now lists its six cases. A token that cannot be loaded propagates unchanged, as `RefreshError` does (#207). AC2.5 states the seeded file's keys, `"refresh_token": null` included. |
| 20261201 | Caliper | 2, Spec defect, blocking: DR7 doesn't say where the pre-login message is printed relative to the `get_credentials()` attempt. Today it prints before `get_service()` (`gdocs.py:220-221`). If it is placed there, a run with a refreshable token says a URL will be printed and then prints none. Fix: say the message is printed immediately before `login()` runs. | Accepted. DR7 prints the pre-login message immediately before `login()`, and only on the paths that call it. |
| 20261201 | Caliper | 1, Spec defect, non-blocking: DR4's title, "Every way the login fails is a `GDriveAuthError`", overstates its body. The body converts only `AttributeError` and `OAuth2Error`. A network failure in `fetch_token`'s token exchange (a `requests` exception), and oauthlib's scope-change `Warning`, still propagate (`flow.py:455-457`). Retitle the rule to match the two conversions. | Accepted. DR4 is retitled to its two conversions, and states that anything else the call raises propagates unchanged. |
| 20261201 | Caliper | 1, Spec defect, non-blocking: §1.2 requires criteria covering every enumerated call site. The `_get_client` → `get_service` call site (`gdocs.py:125`) is in §2 but no AC exercises it. Every upload exits at `_require_auth` first, and the spec doesn't state why this call site is left out. | Accepted. §2's call-sites row states why `_get_client` is not exercised: every upload exits at `_require_auth` first. |
| 20261201 | Caliper | 1, Spec defect, non-blocking: AC2.7 and AC2.8 path 4 assert only exit code 1. Under `CliRunner`, an uncaught exception also gives `exit_code == 1`, so the check can't tell "exits 1 at its auth check" from a crash (§1.2 proxy rule). Fix: also assert `isinstance(result.exception, SystemExit)`. | Accepted. AC2.7 and AC2.8's failed-login path both assert `isinstance(result.exception, SystemExit)`. |
| 20261201 | Caliper | 2, Spec defect, non-blocking: DR2 says "Nothing outside `gdocs_auth` calls it", but AC2.1–AC2.4's tests call `login()` directly. AC2.9 checks only `workmain/`. Fix: "No application code outside `gdocs_auth`." | Accepted. DR2 reads "No application code outside `gdocs_auth`". |
| 20261201 | Caliper | Existing defect, non-blocking: `tests/test_gdrive.py` `test_10_upload_all_dry_run` patches `is_authenticated` but not `_require_auth`. It therefore runs `get_credentials()` against the real `~/.workmain/integrations/gdrive/`, against `CLAUDE.md` § Client Reference and §6.2. | Recorded. Ray, 20261201: no new issue. #207 owns it: its body names this test and #285's measurement, and its replacement test sets up auth under `tmp_path`. |
| 20261201 | Caliper | Existing defect, non-blocking: `auth.py:68-70` calls `write_text` and then `chmod(0o600)`. A newly created token is readable at the umask mode until the chmod runs. DR5 keeps this "as today" (§3.7). | Accepted: Ray, 20261201, fix it here. `login()` is new code and must not repeat the defect, and DR5 already governs these writes. DR5, AC2.1, AC2.6 |
| 20261201 | Caliper | Pass at e63e9d4, full: 35 items checked, 4 blocking, 6 non-blocking. | n/a |

---

## 1. Scope

**In scope:**

- `workmain/integrations/gdrive/auth.py`:
  - `get_credentials` stops starting a login.
  - A new public `login()` and a constant, `LOGIN_TIMEOUT_SECONDS`.
  - One private token-write helper that both token writes use (DR5).
  - The module docstring, and `get_credentials`'s docstring.
- `workmain/cli/commands/gdocs.py`:
  - `gdocs_auth` calls `login()`.
  - Its docstring (its `--help`) and its pre-login message describe the new flow.
  - `_require_auth`'s docstring.
- `tests/test_gdrive.py`: tests of `get_credentials`, `login()`, `gdocs auth` and the upload commands' auth check.
- `docs/dev/results/GDOCS_AUTH_LOGIN_RESULTS.md`: the results artifact.

**Out of scope:**

- `RefreshError` handling (#61) and the exit-3 mapping for Drive auth failures: #207, under its narrowed Q3. A refused refresh still escapes uncaught (DR6).
- `is_authenticated()` and what `gdocs auth` and `gdocs status` count as authenticated: #207 (design study Q3).
- Converting `gdocs.py` to a service and the `Renderer`: #207. The functions this spec touches keep their current `console.print` form.
- `requirements.txt`: 1.2.0 already provides `run_local_server` (design study F12). Bringing pins current is #128.
- `workmain/integrations/gdrive/__init__.py`: `login()` has one caller, which imports from `auth.py` directly, so the package exports stay as they are.
- `workmain/workflows/eod_workflow.py`: its Drive step runs `gdocs upload all` in a subprocess, and the step needs no change. The fail-fast behaviour it gains comes from DR1 (AC2.7).
- #318 (`--force` adds a second Drive copy) stays parked (design study F13).
- `tests/test_gdrive.py` `test_10_upload_all_dry_run`, which reads the real `~/.workmain/integrations/gdrive/`: #207 owns it (Ray, 20261201), and it stays `xfail`.

## 2. Verified current state

Verified at `6266f4f`. Application source there is identical to `main` `b66a323`: the commits between them only add the design study.

| Claim | Evidence (file:line, symbol) |
| --- | --- |
| `get_credentials` starts a login whenever there is no token, or the token is not valid and cannot be refreshed. It calls `flow.run_console()`. | `auth.py:56-65` `get_credentials` |
| After a refresh or a new login, `get_credentials` writes the token: `TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)`, `TOKEN_PATH.write_text(creds.to_json())`, `TOKEN_PATH.chmod(0o600)`. | `auth.py:67-70` |
| A missing `credentials.json` raises `GDriveAuthError` before any token is read. | `auth.py:45-50` |
| The installed `google-auth-oauthlib` 1.2.0 has no `run_console`. Its `InstalledAppFlow` has `authorization_url`, `authorized_session`, `credentials`, `fetch_token`, `from_client_config`, `from_client_secrets_file`, `redirect_uri` and `run_local_server`. | *Probe*: `dir(InstalledAppFlow)`; `pip show google-auth-oauthlib`; design study F1 |
| `run_local_server(host='localhost', bind_addr=None, port=8080, authorization_prompt_message=…, success_message=…, open_browser=True, redirect_uri_trailing_slash=True, timeout_seconds=None, token_audience=None, browser=None, **kwargs)`. `open_browser=False` skips `webbrowser`. The prompt message is printed with `{url}` filled in. | `.venv/.../google_auth_oauthlib/flow.py:371-462` |
| Binding `localhost` with port `0` gets an IPv4 loopback socket on a free port: `('127.0.0.1', <port>)`, `AF_INET`. | *Probe*: `wsgiref.simple_server.make_server('localhost', 0, …)` |
| A timeout raises `AttributeError: 'NoneType' object has no attribute 'replace'`. A redirect carrying `error=access_denied` raises `oauthlib.oauth2.rfc6749.errors.AccessDeniedError`, and one with no code raises `MissingCodeError`. Both are `OAuth2Error` subclasses. | *Probe*: real `InstalledAppFlow.from_client_config` with an invented client, `run_local_server(open_browser=False, port=0, timeout_seconds=0.2)`, and `fetch_token(authorization_response=…)`; `flow.py:450-454`, `477-504` `_RedirectWSGIApp` |
| The OAuth client is a Desktop client whose `redirect_uris` is `['http://localhost']`. A Windows browser reaches a loopback server in WSL on this machine. | design study F3, F5 (Ray's live check, 20261201) |
| Every upload command calls `_require_auth()` before its work, and `_require_auth` turns `GDriveAuthError` into "Not authenticated. Run: workmain gdocs auth", exit 1. `_get_client` does the same for `get_service()`. | `gdocs.py:106-119` `_require_auth`, `122-128` `_get_client`; `gdocs_upload_notes`, `gdocs_upload_report`, `gdocs_upload_clockify`, `gdocs_upload_all` |
| `gdocs_auth` returns early when `not reauth and is_authenticated()`. Otherwise it prints a copy-paste instruction, calls `get_service()` and turns `GDriveAuthError` into "Authentication failed", exit 1. It then runs `ensure_period_structure`. | `gdocs.py:195-241` `gdocs_auth` |
| The EOD's Drive step runs `workmain gdocs upload all` with `timeout=TIMEOUT_INTERACTIVE` (1800) and captures output when the run is not interactive. | `eod_workflow.py:1185-1236` `_run_gdocs_step`; `self_invoke.py:41` |
| Call sites of `get_credentials` and `get_service`, found by `git grep -n -E '\b(get_credentials\|get_service)\b' -- . ':!docs/archive' ':!docs/dev'`. Each one is read as a call on the `auth.py` function. | `gdocs.py:113` (`_require_auth`), `gdocs.py:125` (`_get_client`), `gdocs.py:224` (`gdocs_auth`), `auth.py:85` (`get_service` → `get_credentials`). Re-exports only: `gdrive/__init__.py:10-11`, `18-19`. Docstring only: `client.py:39`, `gdocs.py:109`. History only: `CHANGELOG.md:2869`. `_get_client`'s call (`gdocs.py:125`) is not exercised by a criterion: each upload command calls `_require_auth()` before `_get_client()`, so without a usable token it exits at `_require_auth`, which AC2.7 covers. With a usable token, `get_credentials` returns the same credentials at both calls. No reference by name through `getattr` (`git grep -n -E "getattr\([^)]*(gdrive\|auth)"` over `workmain tests automation scripts`: none). No test calls either. |
| No test covers `auth.py`. The `gdocs` tests patch `is_authenticated`, `_require_auth` and `_get_client`. | `tests/test_gdrive.py:225-294`; design study F11 |
| Suite baseline: `1880 passed, 0 failed, 0 skipped` (plus 1 xfailed, 3 xpassed). | bare `pytest` at `6266f4f` |

## 3. Design rules

- **DR1 — `get_credentials` never starts a login.** It never refers to `InstalledAppFlow`. Its signature, `get_credentials() -> Credentials`, is unchanged. Its cases, in order:
  1. `credentials.json` is missing: `GDriveAuthError`, unchanged.
  2. `TOKEN_PATH` does not exist: `GDriveAuthError`, with a message naming `workmain gdocs auth`.
  3. The loaded token is valid: it is returned.
  4. The loaded token is expired and has a refresh token: it is refreshed, written (DR5) and returned. A `RefreshError` propagates (DR6).
  5. Any other loaded token that is not valid: `GDriveAuthError`, with a message naming `workmain gdocs auth`.
  6. A `token.json` that `Credentials.from_authorized_user_file` cannot load raises what it raises today (`ValueError` for missing keys, which google-auth 2.56.0's `from_authorized_user_info` checks for `refresh_token`, `client_id` and `client_secret`, or a JSON decode error). That propagates unchanged: mapping auth failures to one error is #207's (DR6). `gdocs auth` recovers from it, because `is_authenticated()` returns `False` on any exception and `login()` never reads the token.
- **DR2 — `login()` is the only login, and `gdocs auth` is its only caller.** `login() -> Credentials` is a public function of `workmain/integrations/gdrive/auth.py`, which `docs/ARCHITECTURE.md` §2 makes the owner of Drive authentication. It raises the same `GDriveAuthError` as `get_credentials` when `credentials.json` is missing, before building a flow. No application code outside `gdocs_auth` calls it; tests call it directly.
- **DR3 — The flow is the library's loopback server, and WorkmAIn opens no browser.** `login()` builds the flow with `InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_PATH), SCOPES)` and calls `run_local_server(open_browser=False, port=0, timeout_seconds=LOGIN_TIMEOUT_SECONDS, authorization_prompt_message=<text>)`. The text tells the user to open the URL in a browser on this computer and sign in, and includes `{url}`. Its wording is the implementer's.
- **DR4 — A timeout or a refused sign-in is a `GDriveAuthError`, and a failed login writes nothing.** `LOGIN_TIMEOUT_SECONDS = 300` is a module constant of `auth.py`. An `AttributeError` raised by the `run_local_server` call, the 1.2.0 timeout, becomes a `GDriveAuthError` saying no sign-in arrived within the timeout. An `oauthlib.oauth2.rfc6749.errors.OAuth2Error`, a refused or malformed redirect, becomes a `GDriveAuthError` carrying the error. The conversion wraps only that call. Anything else the call raises, such as a `requests` exception from the token exchange or oauthlib's scope-change `Warning` (`flow.py:455-457`), propagates unchanged. `TOKEN_PATH` is written only after the call returns, so any failure leaves an existing token as it was.
- **DR5 — The token file is never readable by anyone but its owner, at any point of a write** (§3.7). Both writes, after a refresh in `get_credentials` and after a login in `login()`, go through one private helper. It creates the parent directory if missing, as today, then opens `TOKEN_PATH` with `os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)`, so a new file is created at mode 600. It calls `os.fchmod(fd, 0o600)` before writing, so an existing file with a wider mode is narrowed before any content goes in. It then writes `creds.to_json()` through `os.fdopen(fd, "w")`. No `chmod` follows the write. These are standard-library mechanisms (§3.8).
- **DR6 — Outside the split, auth behaviour is unchanged.** A `RefreshError` from `creds.refresh` propagates as it does today (#61, #207). `is_authenticated()` is unchanged. `get_service()` still calls `get_credentials()`, and so never logs in.
- **DR7 — `gdocs auth` adds no decision of its own.** The early return on `not reauth and is_authenticated()` stays as it is. On every other path, `gdocs_auth` prints the pre-login message, then calls `login()`, then `get_service()` and `ensure_period_structure` as today. That is the place where it calls `get_service()` today, and where that call used to start the login. A `GDriveAuthError` from `login()` or `get_service()` is reported as "Authentication failed" with exit 1, as today. The pre-login message is printed immediately before `login()`, so it appears only when a login runs. The message and the docstring describe DR3's flow: a URL is printed, it is opened in a browser on this computer, WorkmAIn opens none itself, and it waits up to five minutes for Google's redirect to `localhost`. Without `--reauth`, a token whose access token has expired makes `is_authenticated()` false, so `gdocs auth` asks for a sign-in rather than refreshing (Decision Log, Ray, finding 1).

## 4. Steps

| Step | Deliverable | Files |
| --- | --- | --- |
| 1 | **Split the load from the login in `auth.py`.** `get_credentials` per DR1. `login()` and `LOGIN_TIMEOUT_SECONDS` per DR2–DR5. The module docstring and `get_credentials`'s docstring describe the split and the loopback flow, and `login()` has a §3.5 docstring with `Returns:` and `Raises:`. Tests for AC2.1–AC2.6 added. `gdocs_auth` is not yet changed, so after this step `gdocs auth` with no token reports "Authentication failed" instead of an `AttributeError`. The suite stays green. | `workmain/integrations/gdrive/auth.py`, `tests/test_gdrive.py` |
| 2 | **`gdocs auth` logs in through `login()`.** `gdocs_auth` per DR7, its docstring and pre-login message per DR7, and `_require_auth`'s docstring stating that `get_credentials` raises `GDriveAuthError` when a login is needed and never starts one. Tests for AC2.7 and AC2.8 added. | `workmain/cli/commands/gdocs.py`, `tests/test_gdrive.py` |
| 3 | **Results artifact.** Every acceptance criterion checked against the delivered code. AC1.1 and AC3.1 are recorded `Not met`, `Awaiting Ray` (§1.2). | `docs/dev/results/GDOCS_AUTH_LOGIN_RESULTS.md` |

### Authorization points

None. AC1.1 is Ray's own CLI run on the working branch (§2.6). It replaces `~/.workmain/integrations/gdrive/token.json`, which is normal operation of `gdocs auth`, not a step of this spec.

## 5. Acceptance criteria

Tests named here are in `tests/test_gdrive.py`. A test's paths sit under `tmp_path`: `CREDENTIALS_PATH` and `TOKEN_PATH` are patched there, with an invented client secrets file where one is needed. No test reads `~/.workmain/` or calls Google.

| AC | Criterion | How it is checked |
| --- | --- | --- |
| AC1.1 | `gdocs auth --reauth` obtains and saves a new token through the loopback flow on WSL, with no browser launched by WorkmAIn, and the uploads then authenticate with it. Entry path: the `workmain` CLI, on the working branch. | Ray runs `workmain gdocs auth --reauth`, opens the printed URL in his Windows browser and signs in; then `workmain gdocs upload notes --dry-run`. Each exits 0, recorded in the results artifact as `Ray, <YYYYMMDD>: …`. If the redirect does not reach WSL, the run stops and goes to Ray for the Option B fallback (Decision Log, Q1). |
| AC2.1 | `login()` calls only methods the real `InstalledAppFlow` has, with DR3's arguments, and writes the token it obtains to `TOKEN_PATH` so that it is never wider than mode 600 (DR5). | A test patches `workmain.integrations.gdrive.auth.InstalledAppFlow` with `autospec=True`, so its `from_client_secrets_file` returns an autospecced instance whose `run_local_server` returns a real `google.oauth2.credentials.Credentials`. It asserts the call's `open_browser=False`, `port=0` and `timeout_seconds=LOGIN_TIMEOUT_SECONDS`, the token file's JSON, and `stat.S_IMODE(mode) == 0o600`. Under a permissive `os.umask(0o022)` set and restored by the test, spies wrapping the real `os.open` and `os.fchmod` in `workmain.integrations.gdrive.auth` show `TOKEN_PATH` opened with `O_CREAT` and mode `0o600`, and `fchmod(fd, 0o600)` called before the file has content. A spy on `pathlib.Path.chmod` and `os.chmod` shows neither is called. Together these stand for the property, that the file is at no point wider than 600 (DR5). The autospec refuses any method the real class lacks, so the test fails against a call to `run_console`. |
| AC2.2 | A login nobody completes ends with a `GDriveAuthError` once the timeout passes, and leaves no token. | A test sets `LOGIN_TIMEOUT_SECONDS` to a fraction of a second, writes an invented client secrets file, and calls `login()` on the real, unpatched `InstalledAppFlow`. It binds a loopback port and receives no request. It asserts `GDriveAuthError` and that `TOKEN_PATH` does not exist. |
| AC2.3 | A refused sign-in ends with a `GDriveAuthError` and leaves an existing token unchanged. | A test with an autospecced flow whose `run_local_server` raises `oauthlib.oauth2.rfc6749.errors.AccessDeniedError` asserts `GDriveAuthError`, and that a `TOKEN_PATH` seeded before the call still holds its seeded bytes. |
| AC2.4 | `login()` with no `credentials.json` raises `GDriveAuthError` without building a flow. | A test asserts `GDriveAuthError` and that the patched `InstalledAppFlow.from_client_secrets_file` was not called. |
| AC2.5 | `get_credentials()` never starts a login. Where a login would be needed, it raises `GDriveAuthError` naming `workmain gdocs auth`. | A test, parametrized over no token file and over a token file that is expired with no refresh token, asserts `GDriveAuthError`, that its message contains `workmain gdocs auth`, and that the patched `InstalledAppFlow` was never used. The second case's file holds `token`, `token_uri`, `client_id`, `client_secret`, `scopes`, an `expiry` in the past and `"refresh_token": null`. The key must be present, because a file without it raises `ValueError` (DR1, case 6). |
| AC2.6 | `get_credentials()` still refreshes an expired token that has a refresh token, writes it through DR5's helper so that it is never wider than 600, and does not log in. | A test seeds an expired token with a refresh token at mode `0o644`, patches `Credentials.refresh` to set a new token and expiry, and asserts the returned credentials, the rewritten file, its mode 600, and that `InstalledAppFlow` was never used. The same `os.fchmod` spy as AC2.1 shows the existing file narrowed to 600 before content was written, and the `chmod` spies show no `chmod` after it (DR5). |
| AC2.7 | Without a usable token, each upload command exits 1 at its auth check and never starts a login. Entry paths: `gdocs upload notes`, `report`, `clockify` and `all`. The EOD's Drive step reaches the same check through `gdocs upload all` in a subprocess, so the `all` case covers it; the subprocess wrapper itself is unchanged and not run. | A `CliRunner` test, parametrized over the four subcommands, with `GDRIVE_TIMECARDS_ROOT` set, a client secrets file and no token, asserts exit code 1, `isinstance(result.exception, SystemExit)` so that a crash cannot pass as the auth check's exit, and that the patched `InstalledAppFlow` was never used. |
| AC2.8 | `gdocs auth` logs in on every path except its early return, and reports a failed login with exit 1 (DR7). Entry paths: `gdocs auth` with a valid token, which returns early; `gdocs auth --reauth` with a valid token; `gdocs auth` without a valid token; and `gdocs auth --reauth` when `login()` raises `GDriveAuthError`. | One `CliRunner` test per path, with `GDRIVE_TIMECARDS_ROOT` set and `is_authenticated`, `login`, `get_service` and `GDriveClient` patched at `workmain.cli.commands.gdocs`, so no token is read and nothing reaches Google. The first asserts exit 0 and that neither `login` nor `get_service` was called. The second and third assert exit 0, `login` called once, and `get_service` called after it. The fourth asserts exit 1, `isinstance(result.exception, SystemExit)`, and that neither `get_service` nor `GDriveClient` was called. |
| AC2.9 | `login()` has one caller, `gdocs_auth` (DR2). | `git grep -n -w 'login' -- workmain` returns the definition in `auth.py`, its own docstring and messages, and the call and import in `gdocs.py`, and no other call. |
| AC3.1 | `gdocs auth`'s help text and pre-login message describe the flow it runs (DR3, DR7). | Ray reads `workmain gdocs auth --help` and the message printed in his AC1.1 run against DR3 and DR7, and states the result. |
| AC4.1 | The full suite passes. | Bare `pytest` reports 0 failed. |

AC1.1 maps to the issue's first criterion, AC2.1–AC2.9 to its second, AC3.1 to its third and AC4.1 to its fourth. AC2.1 restates the second criterion's test location (Decision Log).

## 6. Test plan

- **Baseline before this work:** 1880 passed, 0 failed, 0 skipped (plus 1 xfailed, 3 xpassed), from a bare `pytest` at `6266f4f`.
- **Expected after:** 1895 passed, 0 failed, 0 skipped (plus 1 xfailed, 3 xpassed). The 15 new tests: AC2.1–AC2.4 one each, AC2.5 two, AC2.6 one, AC2.7 four, AC2.8 four.
- **Test files:** `tests/test_gdrive.py`. Two new classes: `TestGDriveAuth` for `get_credentials` and `login()` (AC2.1–AC2.6), and `TestGDocsAuthCommand` for the CLI paths (AC2.7, AC2.8). The `gdocs` command is not converted to the `Renderer` (#207), so the CLI tests assert exit codes and the calls they spy on, not printed text (§6.2). `test_10_upload_all_dry_run` stays `xfail` for #207.

## 7. Risks and rollback

- **The redirect may not reach WSL at AC1.1.** Ray's live check (design study F5) makes this unlikely, and a `.wslconfig` change to mirrored networking or `localhostForwarding=false` would break it later. If it fails, the login ends with DR4's timeout error, the old token is kept, and the decided fallback is Option B (Decision Log, Q1), which goes back to Ray before any change.
- **A later library may signal a timeout differently.** AC2.2 runs the real class, so a version bump (#128) that changes the signal fails that test.
- **The listener's socket stays open until the process exits after a timeout,** because 1.2.0 raises before `server_close()`. `gdocs auth` exits immediately afterwards, so the port is freed then.
- **Rollback:** each step is one commit and reverts on its own. Reverting step 2 alone leaves `gdocs auth` reporting "Authentication failed" without a token, as the end of step 1 does. Reverting both restores the `AttributeError`. Neither revert touches `token.json`.
