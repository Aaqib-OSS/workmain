# `gdocs auth` login flow — Implementation Results

**Status:** Shipped

**Author:** Anvil

**Date:** 20261201

**Spec:** `../specs/GDOCS_AUTH_LOGIN_SPEC.md`

**Released as:** v1.64.1 (tag v1.64.1)

---

## 1. Summary

The code is complete. `get_credentials` no longer starts a login. It loads the token, refreshes an expired one, and otherwise raises `GDriveAuthError` naming `workmain gdocs auth`. The new `login()` runs the library's loopback flow, `run_local_server(open_browser=False, port=0, timeout_seconds=LOGIN_TIMEOUT_SECONDS)`, and `gdocs auth` is its only caller. Both token writes go through one helper that creates the file at mode 600, or narrows an existing one to 600, before any content goes in. Every criterion that runs in the suite is met.

## 2. What shipped, by step

| Step | Delivered | Files changed | Tests |
| --- | --- | --- | --- |
| 1 | `get_credentials` per DR1; `login()`, `LOGIN_TIMEOUT_SECONDS` and the private `_write_token` per DR2–DR5; module and `get_credentials` docstrings; `login()` docstring with `Returns:` and `Raises:`. Commit `2e47af7` | `workmain/integrations/gdrive/auth.py`, `tests/test_gdrive.py` | +7 (`TestGDriveAuth`) |
| 2 | `gdocs_auth` calls `login()` before `get_service()` on every path but its early return (DR7); its docstring and pre-login message describe the loopback flow; `_require_auth`'s docstring. Commit `b4df739` | `workmain/cli/commands/gdocs.py`, `tests/test_gdrive.py` | +8 (`TestGDocsAuthCommand`) |
| 3 | This artifact | `docs/dev/results/GDOCS_AUTH_LOGIN_RESULTS.md` | 0 |

## 3. Acceptance criteria

| AC | Status | Evidence |
| --- | --- | --- |
| AC1.1 | Met | Ray, 20261201: Ran `workmain gdocs auth --reauth` on the working branch, opened the printed URL in the Windows browser, then ran `workmain gdocs upload notes --dry-run`; each exited 0. |
| AC2.1 | Met | `tests/test_gdrive.py::TestGDriveAuth::test_login_runs_the_loopback_flow_and_creates_the_token_at_600` passed. Autospecced `InstalledAppFlow`; asserts `open_browser=False`, `port=0`, `timeout_seconds=LOGIN_TIMEOUT_SECONDS`, the token JSON, mode 600, one `os.open` of `TOKEN_PATH` with `O_CREAT` and `0o600` under umask `0o022`, `fchmod(fd, 0o600)` at size 0, and no `os.chmod` or `Path.chmod`. `auth.py` `_write_token`, `login` |
| AC2.2 | Met | `tests/test_gdrive.py::TestGDriveAuth::test_login_with_no_sign_in_times_out_with_gdrive_auth_error_and_no_token` passed: the real `InstalledAppFlow`, `LOGIN_TIMEOUT_SECONDS = 0.2`, `GDriveAuthError`, no `TOKEN_PATH` |
| AC2.3 | Met | `tests/test_gdrive.py::TestGDriveAuth::test_login_refused_by_google_raises_gdrive_auth_error_and_keeps_the_token` passed: `AccessDeniedError` becomes `GDriveAuthError`, and the seeded token's bytes are unchanged |
| AC2.4 | Met | `tests/test_gdrive.py::TestGDriveAuth::test_login_without_client_secrets_raises_before_building_a_flow` passed: `GDriveAuthError`, and `from_client_secrets_file` is not called |
| AC2.5 | Met | `tests/test_gdrive.py::TestGDriveAuth::test_get_credentials_needing_a_login_raises_and_never_logs_in[missing]` and `[expired_without_refresh_token]` passed: the message contains `workmain gdocs auth`, and the patched `InstalledAppFlow` has no calls. The seeded file carries `"refresh_token": null` and the other keys the AC names |
| AC2.6 | Met | `tests/test_gdrive.py::TestGDriveAuth::test_get_credentials_refreshes_an_expired_token_and_narrows_the_file_to_600` passed: a file seeded at `0o644` is refreshed, rewritten and at mode 600; `fchmod(fd, 0o600)` runs at size 0; no `chmod`; no `InstalledAppFlow` call |
| AC2.7 | Met | `tests/test_gdrive.py::TestGDocsAuthCommand::test_upload_without_a_token_exits_1_at_the_auth_check_and_never_logs_in[notes]`, `[report]`, `[clockify]` and `[all]` passed: exit 1, `isinstance(result.exception, SystemExit)`, and no `InstalledAppFlow` call |
| AC2.8 | Met | All four paths passed in `tests/test_gdrive.py::TestGDocsAuthCommand`. Early return: `test_auth_with_a_valid_token_returns_early_without_logging_in`. `--reauth` with a valid token, and no valid token: `test_auth_logs_in_then_builds_the_service[reauth_with_a_valid_token]` and `[no_valid_token]` (`login` once, then `get_service`). Failed login: `test_auth_reauth_with_a_failed_login_exits_1_without_building_the_service` (exit 1, `SystemExit`, no `get_service`, no `GDriveClient`) |
| AC2.9 | Met | `git grep -n -w 'login' -- workmain` at `b4df739` returns 12 hits, only one of them a call; each is classified in § 5 AC2.9 hits |
| AC3.1 | Met | Ray, 20261201: `workmain gdocs auth --help` and the pre-login message in the AC1.1 run, read against DR3 and DR7 |
| AC4.1 | Met | Bare `pytest` at `b4df739`: 1895 passed, 0 failed, 0 skipped (plus 1 xfailed, 3 xpassed) |

## 4. Deviations and decisions

| # | Departure or ambiguity | Step stopped at | Resolution | Resolved by |
| --- | --- | --- | --- | --- |
| 1 | AC2.9 listed the lines its `git grep` returns. The docstrings steps 1 and 2 require (`auth.py`'s module and `get_credentials` docstrings, and `_require_auth`'s) also contain the word, so the output could not match the list. The property held. | 2 | Option (b): Spanner amended AC2.9 to classify the hits rather than list them (`c47cb8a`), and the spec was re-approved (`1a706b5`). Step 2's code was unchanged. | Ray, 20261201 |

**Decisions below the contract.**

| # | Step | Decision | Considered instead | Why |
| --- | --- | --- | --- | --- |
| 1 | 1 | The private `_require_client_secrets()` holds the missing `credentials.json` check, which both `get_credentials` and `login()` call | Copying the block into `login()` | DR2 requires the same `GDriveAuthError`; one copy keeps one message |
| 2 | 1 | `_write_token` closes the descriptor if `os.fchmod` raises, then re-raises | No handling | Otherwise the descriptor leaks until the process exits |
| 3 | 1 | The prompt text is the module constant `_LOGIN_PROMPT` | An inline string | The test checks it carries `{url}`; wording is the implementer's (DR3) |
| 4 | 1 | `OAuth2Error` is imported from `oauthlib`, which comes in through `google-auth-oauthlib` and is not pinned in `requirements.txt` | Pinning `oauthlib` | DR4 names the class; `requirements.txt` is out of scope (spec § 1; #128) |
| 5 | 1 | The test helpers are module functions (`_patch_auth_paths`, `_seed_token`, `_autospec_flow`, `_spy_token_writes`). The spies wrap the real `os.open`, `os.fchmod`, `os.chmod` and `Path.chmod` and pass every call through | One fixture per helper | §6.2: a test builds what it needs in its own body |
| 6 | 1 | The test module docstring was restructured to pass D205, and its "Phase 7" citation dropped | Keeping the old text | `automation/style_check.py` checks changed lines; §3 bars history citations |
| 7 | 2 | The pre-login message reads its minutes from `LOGIN_TIMEOUT_SECONDS`, which `gdocs.py` imports; the docstring says "five minutes" | "five minutes" in both | The message follows the constant; `--help` is static text |
| 8 | 2 | AC2.8's second and third paths are one test, parametrized over the two paths, with `login` and `get_service` attached to one parent mock to assert their order | Two separate test functions | Identical assertions; it still gives one test node per path |
| 9 | 2 | AC2.7's tests patch only the auth paths and an autospecced `InstalledAppFlow`, so each run reaches the real `_require_auth` and `get_credentials` | Patching `get_credentials` | The criterion is about what the real auth check does |

## 5. Verification

- **Test suite:** 1895 passed, 0 failed, 0 skipped (plus 1 xfailed, 3 xpassed), bare `pytest` at `b4df739`. Baseline: 1880 passed, 0 failed, 0 skipped (plus 1 xfailed, 3 xpassed), re-run before step 1, matching the spec's §6. The 15 new tests are the spec's §6 count.
- **Defect shown before the fix:**
  - The 7 `TestGDriveAuth` tests against `auth.py` at `448599d` failed:
    - 4 because `login` and `LOGIN_TIMEOUT_SECONDS` did not exist.
    - 2 `get_credentials` cases with `TypeError: data must be str, not MagicMock`: the old code started a login through `run_console`.
    - 1, the refresh test, because no `fchmod` ran before content was written, and `chmod` ran after the write.
    - After step 1, all 7 passed.
  - The 4 AC2.8 tests against `gdocs.py` at `2e47af7` failed: `gdocs` had no `login`. After step 2, all 4 passed.
  - The 4 AC2.7 tests against `auth.py` and `gdocs.py` at `448599d` failed on `isinstance(result.exception, SystemExit)`. Each upload exited 1 by crashing with that `TypeError` while starting a login. They pass from step 1 on.
- **Architecture and style:** `python3 automation/architecture_check.py`: 0 new findings at each step. `python3 automation/style_check.py`: PASS at each step.
- **Live verification:** Ray's AC1.1 run on the working branch, 20261201 (§ 3 AC1.1).
- **Close-out:** bare `pytest` at `4078435`: 1895 passed, 0 failed, 0 skipped (plus 1 xfailed, 3 xpassed). On pull request #319 at the release commit `6fc5036`, every check passed: Application suite, Style check on changed lines, Commit messages, Session rules, and CodeQL (Analyze actions and python). `automation/closeout_acs.py` exits 0, and `automation/check_release_integrity.py --no-remote` exits 0 with v1.64.1 in `workmain/__version__.py` and `CHANGELOG.md`.

**AC2.9 hits**, from `git grep -n -w 'login' -- workmain` at `b4df739`:

| Hit | Class |
| --- | --- |
| `workmain/cli/commands/gdocs.py:234` `login()` | The call, in `gdocs_auth` |
| `workmain/cli/commands/gdocs.py:39` | The import |
| `workmain/integrations/gdrive/auth.py:109` `def login() -> Credentials:` | The definition |
| `workmain/cli/commands/gdocs.py:113` | Docstring (`_require_auth`) |
| `workmain/integrations/gdrive/auth.py:5`, `:6` | Docstring (module) |
| `workmain/integrations/gdrive/auth.py:73`, `:74` | Docstring (`get_credentials`) |
| `workmain/integrations/gdrive/auth.py:115` | Docstring (`login`) |
| `workmain/cli/commands/notes.py:264`, `:265`, `workmain/cli/commands/time.py:183` | Help example, `"Fixed login bug"` |

## 6. Follow-ups

| Item | Description | Why deferred |
| --- | --- | --- |
| #317 | Its second criterion's test location becomes `tests/test_gdrive.py`, as AC2.1 restates. Edited at close-out | §1.2 (spec Decision Log) |
| #207 | `RefreshError` handling (#61), what "authenticated" means for `gdocs auth` and `gdocs status`, the service conversion of `gdocs.py`, and `test_10_upload_all_dry_run`, which stays `xfail` | Spec § 1, Out of scope |
| Option B | If AC1.1 shows the redirect does not reach WSL, the paste-back fallback goes to Ray before any change | Spec Decision Log, Q1 |
