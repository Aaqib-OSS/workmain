# gdocs Commands on the Service Layer and the Output Module — Design Study

**Status:** Active

**Kind:** Design study

**Author:** Spanner

**Date:** 20261130

**Read at:** `6b34481`; `auth.py`, `gdocs.py` and `tests/test_gdrive.py` re-read at `013bc8b`, after #317 (§3, F19–F24)

**Originating item:** Issue #207

---

## 1. Purpose

Issue #207 converts the six `gdocs` commands (`workmain/cli/commands/gdocs.py`) to the direction #198 sets. A use case in `workmain/services/` decides, the command builds its unit of work and hands the result to `workmain/cli/output.py`, and behaviour is tested at the service. The issue's census was measured on `main` `b61e321`, 20261012. This study measures it again at `dev` `6b34481`, as §1.1 requires before a spec. It also settles what no earlier conversion needed: a unit-of-work use case that calls another system whose action is recorded under §4.3, and a command test that has to stand in for that system.

## 2. Scope of the read

Read in full:

- `workmain/cli/commands/gdocs.py`
- `workmain/integrations/gdrive/auth.py`, `client.py`, `cache.py`, `__init__.py`
- `workmain/database/repositories/gdrive_repository.py`, `GDriveUpload` in `workmain/database/models.py`, and `NotesRepository.get_by_date` (`workmain/database/repositories/notes_repo.py`)
- `workmain/services/unit_of_work.py`, `workmain/services/exceptions.py`, `clockify_service.py`'s push and pull, and `workmain/cli/commands/clockify.py`'s push and pull
- `workmain/cli/output.py`'s `Renderer` and `WorkmAInGroup`, `workmain/cli/params.py`'s `DateParamType`, and `workmain/cli/interface.py`'s root group
- `tests/mocks/fake_unit_of_work.py` (`FakeNotesRepository`, `FakeUnitOfWork`), and the `fake_uow` and `recording_renderer` fixtures in `tests/conftest.py`
- the EOD call site: `_run_gdocs_step`, `_completed`, `_is_interactive`, `_echo_workmain` and `_prompt_choice` in `workmain/workflows/eod_workflow.py`, and `run_workmain` with `WorkmainRun` in `workmain/utils/self_invoke.py`
- the tests that reach the group: `tests/test_gdrive.py`, and `TestRecordFailureReachesTheOperator` in `tests/test_eod_workflow.py`. `tests/test_meetings_condense.py`'s header was read as the precedent for a command test that reaches another system.
- `docs/standards/` §1.1–§1.3, §2.1–§2.2, §3.8, §4.1, §4.3, §5.6, §6, §6.1, §6.2, §7; `docs/ARCHITECTURE.md` §1–§3
- `docs/archive/design/DESIGN_CLOCKIFY_COMMANDS.md` (#202), `docs/archive/design/DESIGN_UNIT_OF_WORK.md` (#258) Q5, `docs/archive/design/DESIGN_NOTE_TIME_ENTRY_USE_CASES.md` F9
- issues #198, #61, #115, #140, #230, #254, #262, #292

**The checks that enforce a rule this work touches** (§7 locations): `automation/architecture_check.py` (the map, a new service owner), `automation/session_param_check.py` (no session parameter in a use case), `automation/style_check.py` (changed lines, real values), and `.github/workflows/tests.yml`, which runs the suite, the style check and the session searches.

**The §1.3 search by file**, run 20261130 at `6b34481` for each file the work may change:

| File | Open issues returned |
| --- | --- |
| `workmain/cli/commands/gdocs.py` | #207, #115 |
| `tests/test_gdrive.py` | #207, #230, #292 |
| `workmain/workflows/eod_workflow.py` | #115, #37, #192, #142, #222, #117, #254, #143 |
| `tests/test_eod_workflow.py` | #207, #205, #208, #212, #214, #216, #254 |
| `tests/mocks/fake_unit_of_work.py` | #219 |
| `workmain/integrations/gdrive/auth.py` | #61 |
| `workmain/cli/output.py` | #222, and the #198 conversions #205, #208–#216 |
| `tests/test_output.py` | #222 |
| `workmain/services/unit_of_work.py` | #198 |
| `docs/ARCHITECTURE.md` | #263, #261, #262, #147, #159, #295 (`parked`), #205, #208, #211, #212 |
| `workmain/cli/params.py` | #300 (`parked`) |
| `tests/test_fake_unit_of_work.py`, `workmain/integrations/gdrive/client.py`, `cache.py`, `__init__.py`, `workmain/database/repositories/gdrive_repository.py`, `workmain/services/exceptions.py` | none |

The two `parked` issues name files this work may change, but not the code it changes. #295 is about provider defaults in `config/ai_settings.json`. #300 is about splitting comma-delimited options, and no `gdocs` option takes a list. Neither is folded in.

**Not read:** the Drive API's own behaviour beyond what `client.py` calls. Nothing was run against Drive or the live token. The one probe, marked *Probe*, imports `google_auth_oauthlib` and reads nothing under `~/.workmain/`.

## 3. Findings

| # | Finding | Evidence | Severity |
| --- | --- | --- | --- |
| F1 | **The six commands query, decide and print as the issue states.** The file is now 702 lines, not 693. Two reads differ from the census. `upload notes` checks `already_uploaded` before its dry run, so a dry run of an uploaded day reports the skip. `upload report` and `upload clockify` check only whether the staging file exists in their dry run, and skip the duplicate check. | `gdocs.py:340-374`, `442-449`, `525-532` | — |
| F2 | **Decisions that move to the service unchanged.** (a) The Drive path is `<GDRIVE_TIMECARDS_ROOT>/YYYYMM/<Raw_Notes, Reports or Clockify>/`. (b) The file names are `Daily_Notes_YYYYMMDD.md`, `daily_internal_YYYY-MM-DD.md` and `Clockify_YYYYMMDD.pdf`, with their staging folders. (c) An upload is skipped when `already_uploaded(filename, date, type)` holds, unless `--force` is given. (d) The notes markdown is built by `_format_notes_markdown`, from `get_by_date` in `created_at` order. A note with no tags shows as `[internal-only]`, and a note with no `created_at` shows `00:00`. An empty day still uploads a file with a header and footer. (e) A missing report or PDF is an error, with the command that makes it as a hint. (f) `auth` reuses a valid token unless `--reauth` is given, then verifies the current month's folders. (g) `status` shows the auth state, then only when authenticated the token path, the root folder, the cached folders and the last five uploads. (h) `upload all` runs notes, report and Clockify in that order. After a failed upload it asks whether to continue, then prints a summary in which a step never reached is shown as `skipped`. | (a) `client.py:103-155`; (b) `gdocs.py:345-346`, `436-439`, `521-522`; (c) `354`, `463`, `546`; (d) `132-167`, `notes_repo.py:142-155`; (e) `451-456`, `534-539`; (f) `211-241`; (g) `259-305`; (h) `599-702` | — |
| F3 | **Each upload calls Drive inside an open `session_scope()`.** `upload notes`, `report` and `clockify` open a scope for the duplicate check and keep it open across the staging write, `ensure_period_structure` and `upload_file`. `_record_upload` then opens a `record_scope()` inside it. The open scope has only read, so nothing is lost today. But §5.6 has a command close its scope before it calls a service that acts outside WorkmAIn, and §4.1 lets a use case make an outside call only while its unit of work holds no write. | `gdocs.py:348-397`, `458-483`, `541-566`, `56-79` | Medium |
| F4 | **Exit codes and output streams today, by path.** A missing `GDRIVE_TIMECARDS_ROOT` exits 1, with its message on stdout. A missing `credentials.json` raises `GDriveAuthError`, which is caught and exits 1 on stdout. A missing token, or one that cannot be refreshed, exits 1 through the root group's `Error:` line (F5). A Drive API error exits 1 on stdout. A missing staging report or PDF exits 1 on stdout. An upload that was already done exits 0 with a `⚠` line on stdout. A bad `--date` is a `click.BadParameter` raised in the command body, which Click reports as a usage error, exit 2. `upload all` exits 0 whenever its pre-checks pass, whatever the uploads did (F9). After a failed upload, an `EOF` at its question raises `click.Abort`, which exits 1 with `Aborted!` on stderr (F11). `status` always exits 0. | `gdocs.py:94-130`, `226-241`, `404-406`, `451-456`, `490-492`, `534-539`, `573-575`, `82-91`, `606-677`; `output.py:445-468` | High |
| F5 | **An upload's auth check can try to log in, and that crashes.** `_require_auth` calls `get_credentials`. Its docstring says the call "only raises if interactive login is required", but `get_credentials` never raises in that case; it starts the login. Missing `credentials.json` raises `GDriveAuthError`. With no token, or with a refresh token that cannot be used, it calls `InstalledAppFlow.run_console()`. *Probe:* `google-auth-oauthlib` 1.2.0 is installed, and `hasattr(InstalledAppFlow, 'run_console')` is `False`. So that path raises `AttributeError`, which the root `WorkmAInGroup` reports as `Error: AttributeError: …`, exit 1. A refresh that Google refuses raises `google.auth.exceptions.RefreshError`, which nothing catches, so it also exits 1 through the root group. That is #61. To meet Ray's decision of 20261014 that a Drive auth failure exits 3, uploads need a credential load that never starts a login and raises one error for every way auth can fail. A use case cannot prompt. Superseded at `013bc8b` by F19. | `gdocs.py:106-119`; `auth.py:28-72`; *Probe*; issue #61 | High |
| F6 | **`gdocs auth` cannot obtain a new token.** Every path that needs one, `--reauth` or no token at all, reaches `run_console()`, which this library version does not have (F5). Uploads work only while the existing token can still be refreshed. One is present on this machine (checked for existence only). The search found no issue covering this (`run_console`, `InstalledAppFlow`, `gdocs auth`). Fixing it means choosing a login flow for WSL, which is outside the conversion. Fixed by #317 at `013bc8b` (F19). | `auth.py:60-65`; *Probe* | High |
| F7 | **`gdocs status` reports "Not authenticated" for a token that uploads can still use.** `is_authenticated` loads the token and returns `creds.valid` without refreshing, so a token whose access token has expired but whose refresh token works counts as not authenticated. `status` then hides the folders and uploads. This is a decision the conversion keeps. No issue covers it (searched `is_authenticated`, `gdocs status`). | `auth.py:89-105`; `gdocs.py:260-274` | Medium |
| F8 | **The duplicate message promises an overwrite that `--force` does not do.** The skip line says `Use --force to overwrite`. `--force` only bypasses the check, and `upload_file` calls `files().create`, which adds a second file to Drive. A backdated EOD passes `--force` on every run, so each backdated run adds another copy of each file. Inside `upload all`, a skipped upload is recorded as `(True, filename)` and summarised as `✓ … → <dest><filename>`, the same as an upload. | `gdocs.py:354-359`, `609-612`, `695-697`; `client.py:188-199`; `eod_workflow.py:1188-1191` | Medium |
| F9 | **`upload all` reports a failed upload as a success to the EOD.** A sub-upload that exits, such as one with no staging PDF, is caught as `SystemExit` and recorded as `upload failed`, which drops the cause. The summary shows `✗`, the command exits 0, and `_run_gdocs_step` prints `✓ All files uploaded to Google Drive`. Under §5.6 a result that partly fails carries an `error`, which the command raises after rendering, so the converted `upload all` exits non-zero here. That is a contract change at the EOD (F10). | `gdocs.py:608-618`, `675-677`; `eod_workflow.py:1209-1233`; §5.6 Errors and exit codes | High |
| F10 | **The EOD Drive step is the only reader of a gdocs exit code, and its policy already covers every code.** `git grep -n gdocs -- workmain scripts automation` finds the command run only in `_run_gdocs_step`, as `gdocs upload all --date YYYYMMDD`, with `--force` when backdated. Interactive, it does not capture output, so the child's question reaches the operator. On any non-zero exit it prints the code and asks `Not authenticated. Skip Drive upload? [Y/n]`: yes gives `COMPLETED`, no gives `FAILED`. Non-interactive, it captures output and returns `FAILED` with `failure_message`, which carries stderr. A timeout is `FAILED`. Exits 1 and 3 from the converted command reach these same branches. The interactive question names auth for every non-zero exit. Once F9's exit changes, that includes a missing staging file. | `eod_workflow.py:1185-1237`; `self_invoke.py:77-88`, `100-138` | Medium |
| F11 | **Unattended, a failed upload ends `upload all` at its question.** The Slack-started EOD runs the child with stdin not a terminal. `click.prompt` reads `EOF` and raises `Abort`, so the child exits 1 with `Aborted!`, no summary, and no cause in the step's `error`. The conversion keeps the question (F2(h)). Moving it out of the child is #115, which is blocked by #254 and marked by Ray, 20261030, to be re-read against #254's design before any spec. | `gdocs.py:632-640`, `654-662`; `eod_workflow.py:94-103`, `1199-1216`; issue #115 | Medium |
| F12 | **Tests, measured again.** `tests/test_gdrive.py` holds 14 tests. Six test no command: `test_01`–`test_04` (the repository, where `test_04` is #230's to delete with `get_uploads_for_date`) and `test_05`–`test_06` (the cache). Eight reach the commands or their helpers: `test_07`, `test_08`, `test_09`, `test_09b` (`_format_notes_markdown`), `test_10_upload_all_dry_run` (xfail for #207), `test_t18` (`_record_upload`'s `record_scope()`), and `test_t23` and `test_t28` (a failed record through `upload notes` and `upload all`, patching `_require_auth`, `_get_client`, the staging paths and `record_upload`). At `6b34481` the file gives 13 passed and 1 xpassed. `test_10` passes on this machine because a live token is present, the dependency on `~/.workmain/` that #285 measured. In `tests/test_eod_workflow.py`, `test_t29` and `test_t30_to_t32[gdocs]` drive `_run_gdocs_step` with `run_workmain` returning exit 0. No test drives a non-zero exit there. The suite collects 1884. Re-measured at `013bc8b` in F22. | `pytest --collect-only -q tests/test_gdrive.py`; `pytest -q tests/test_gdrive.py tests/test_eod_workflow.py::TestRecordFailureReachesTheOperator` (18 passed, 1 xpassed); `pytest --collect-only -q` | — |
| F13 | **The fakes lack what the use cases will read.** `UnitOfWork.REPOSITORIES` already holds `gdrive_uploads` and `notes`. `FakeUnitOfWork.REPOSITORIES` has no `gdrive_uploads`, and `FakeNotesRepository` has no `get_by_date`. §6.2 requires each fake method to be tested against the real one. | `unit_of_work.py:56-69`; `fake_unit_of_work.py:317-370`, `709-716` | — |
| F14 | **No service owns Drive uploads.** `docs/ARCHITECTURE.md` §2 names the repository (`workmain/database/repositories/`, one per table) and the integration (`workmain/integrations/gdrive/`, "authentication and calls, nothing else"). It names no service for what is uploaded, its duplicate check or its records. Under `CLAUDE.md` § Critical Rules (Find the owner first), a new service module is Ray's to approve. | `docs/ARCHITECTURE.md` §2 Application | High |
| F15 | **No conversion has yet given a Drive call the form §4.1 requires.** §4.1: "A use case makes an outside call only while its unit of work holds no write. It receives the outside-call dependency from its caller, and that dependency makes its own §4.3 record." Ray settled this 20261113 in #258's Q5, where two other forms were set aside: a caller passing a second, record-scope unit of work, and a use case building one. #262 is to design the AI provider's dependency. Clockify push, the nearest outside action with a record, is still session-taking (`push(plan, client)` opening its own `record_scope()`) until #281 converts it. `apply_pull` is the one use case entered on a `UnitOfWork(record=True)`, because its whole write is the import. | §4.1; `DESIGN_UNIT_OF_WORK.md:186`, Q5; `clockify_service.py:60-70`, `266-317`, `440-512`; issues #262, #281 | High |
| F16 | **The command tests need a stand-in for Drive and for the files under `~/.workmain/`.** §6.2 has a command test run against the test database with a recording renderer, and has it set up for itself anything it needs from `~/.workmain/` or the network. The precedent for another system is `tests/test_meetings_condense.py`. It replaces the provider at its edge (`provider_manager._provider_manager_instance`), and nothing is patched between the command and the use case. `auth.py`'s `CREDENTIALS_PATH` and `TOKEN_PATH`, and `cache.py`'s `CACHE_PATH`, are module constants built from `Path.home()` at import, so a test that sets `HOME` does not move them. The issue's fourth criterion says "nothing patched" and asks for one test per flag that calls a different service function. §6.2, rewritten after the issue by #285, asks for one test per path: each outcome of a flag, an answer or a pick. #317 set the precedent for the auth paths (F23). | §6.2; `tests/test_meetings_condense.py:1-12`; `auth.py:19-20`; `cache.py:22` | Medium |
| F17 | **The groups are plain `click.group`, and dates are parsed by hand.** `gdocs` and `gdocs upload` are not declared `cls=WorkmAInGroup`, so a test that runs the group directly does not get the exit-3 mapping. `_parse_date_arg` accepts `YYYYMMDD` only. `DateParamType` accepts `YYYYMMDD` and `YYYY-MM-DD` (through `date.fromisoformat` on Python 3.12), plus `today` and `yesterday`. A bad value is still exit 2. The EOD passes `YYYYMMDD`. Which date forms every command accepts belongs to #140. | `gdocs.py:174`, `312`, `82-91`; `params.py:15-36`; `interface.py:79` | Low |
| F18 | **A record failure is reported as §4.3 requires.** `_record_upload` writes one line on stderr, naming the Drive file id, saying the record failed, and saying a later upload will not be recognised as a duplicate. The exit status does not change. `test_t23` and `test_t28` pin this, and `test_t29` and `test_t30` pin how the EOD relays it. | `gdocs.py:56-79`; `tests/test_gdrive.py:296-315`; `tests/test_eod_workflow.py:1635-1650` | — |

### Re-read after #317, at `013bc8b`

Issue #317 shipped 20261201 as a hotfix (v1.64.1, merged to `dev` at `013bc8b`) and changed `workmain/integrations/gdrive/auth.py`, `workmain/cli/commands/gdocs.py` and `tests/test_gdrive.py`. Line numbers in F1–F18 are at `6b34481`; those below are at `013bc8b`.

| # | Finding | Evidence | Severity |
| --- | --- | --- | --- |
| F19 | **`auth.py` now loads and logs in separately.** `get_credentials` returns a valid token, refreshes and saves an expired one that has a refresh token, and otherwise raises `GDriveAuthError` naming `workmain gdocs auth`; it never starts a login. Missing `credentials.json` and a missing token are both `GDriveAuthError`. `login()`, called only by `gdocs auth`, runs the loopback flow and raises `GDriveAuthError` on a timeout or a refused sign-in. Two failures still escape as other types, by #317's DR1 and DR6, which left them to #207: a refused refresh raises `google.auth.exceptions.RefreshError` (#61), and a `token.json` that `Credentials.from_authorized_user_file` cannot load raises `ValueError` or a JSON decode error. `is_authenticated()` is unchanged. So F5's crash is gone: an upload with no usable token now exits 1 on stdout through `_require_auth`'s `GDriveAuthError` branch. | `auth.py:66-106`, `109-146`, `163-179`; `gdocs.py:108-123`; `docs/archive/specs/GDOCS_AUTH_LOGIN_SPEC.md` DR1 case 6, DR6 | High |
| F20 | **`gdocs auth` still decides "already authenticated" by `is_authenticated()`.** It does not refresh, so a token whose access token is over an hour old fails the check, and `gdocs auth` without `--reauth` asks for a sign-in although uploads would refresh it silently. #317 accepted this until #207 redefines "authenticated" (its spec's Decision Log, Caliper finding 1, option (d)). #317's Q3 answer gives #207 what "authenticated" means for both `gdocs auth` and `gdocs status`. This issue's Q3 answer covers `status` only. | `gdocs.py:219-224`; `DESIGN_GDOCS_AUTH_LOGIN.md` Q3; `GDOCS_AUTH_LOGIN_SPEC.md` Decision Log | Medium |
| F21 | **`login()` prints its sign-in URL through the library.** It passes `authorization_prompt_message` to `InstalledAppFlow.run_local_server`, which prints the message itself and then blocks waiting for the redirect. The URL exists only inside that call, so the renderer cannot print it without WorkmAIn building the authorization URL and running the loopback server by hand. The issue's second criterion searches `gdocs.py` only, so this print does not count against it. | `auth.py:32-36`, `127-134` | Low |
| F22 | **Tests, measured again.** `tests/test_gdrive.py` holds 29 tests. #317 added two classes. `TestGDriveAuth` (7) tests `get_credentials` and `login()` at the capability; it is not a test of a command and stays. `TestGDocsAuthCommand` (8) runs `gdocs auth` and the four uploads through `CliRunner`, asserting exit codes and the calls it spies on; these are earlier tests of the gdocs commands, which this conversion replaces (§6.2). `test_10_upload_all_dry_run` stays `xfail` for #207. At `013bc8b`, `tests/test_gdrive.py` with `TestRecordFailureReachesTheOperator` gives 33 passed, 1 xpassed; the suite collects 1899. | `pytest --collect-only -q tests/test_gdrive.py`; `pytest -q tests/test_gdrive.py tests/test_eod_workflow.py::TestRecordFailureReachesTheOperator`; `pytest --collect-only -q` | — |
| F23 | **#317 set how a test puts the auth files under `tmp_path`.** `_patch_auth_paths` writes an invented client-secrets file and points `CREDENTIALS_PATH` and `TOKEN_PATH` under `tmp_path` with `monkeypatch.setattr`; `_seed_token` writes a token with every key google-auth requires. That answers F16's point about module constants built at import. `cache.py`'s `CACHE_PATH` is not covered by it. | `tests/test_gdrive.py:344-373` | — |
| F24 | **Under Q3's answer, `status` refreshes the token.** `get_credentials` saves a refreshed token, so a `status` run on an expired, refreshable token rewrites `token.json`, which `is_authenticated()` never did. The file is the application's own credential state under `~/.workmain/`, and uploads already rewrite it the same way. | `auth.py:98-101` | Low |

## 4. Governing rules and options

**Governing rules.**

- `docs/ARCHITECTURE.md` §1: the command is a surface. It parses, builds a unit of work, calls a use case and renders. The decisions are the application layer's. `workmain/integrations/gdrive/` stays a capability: authentication and calls, no database and no decisions.
- §4.1, unit-of-work form: the caller builds one unit of work for each use-case call, and the use case enters it. A use case makes an outside call only while its unit of work holds no write. The outside-call dependency comes from the caller and makes its own record. A use case that decides not to go ahead raises.
- §4.3: a Drive upload's record commits on its own, in `record_scope()`. A failure to record is reported on stderr and leaves the exit status as it was.
- §5.6: the command parses with Click types, and renders the use case's result, unchanged, through the `Renderer`. `ServiceValidationError` exits 1, `IntegrationError` exits 3. A result that can partly fail carries its `error`, and the command raises it after rendering. A dry run changes nothing and passes `dry_run=True` to `Renderer.report`.
- §6.2: behaviour is tested at the service with `fake_uow`. Each path through a command gets an end-to-end test. A §4.3 record is tested at the function that writes it. Converting code replaces every test of it.

### Settled by existing rules

Each follows from a rule or a precedent. Ray can reverse any of them.

- **Groups and dates (F17).** `gdocs` and `gdocs upload` are declared `cls=WorkmAInGroup`, and `--date` takes `DateParamType`, as #202 did. The EOD's `YYYYMMDD` is still accepted. #140 owns which forms every command accepts.
- **Errors (F4, F5).**
  - A missing `GDRIVE_TIMECARDS_ROOT`, or a missing staging report or PDF, is a `ServiceValidationError`: exit 1, unchanged, now on stderr.
  - A Drive API failure is an `IntegrationError`, exit 3. So is every auth failure, by Ray's decision of 20261014.
  - The two auth failures that still escape `auth.py` as other types (F19), a refused refresh (#61) and a `token.json` that cannot be loaded, are converted to `GDriveAuthError` in `auth.py`, as `client.py` converts every Drive API failure to `GDriveClientError`. Turning a library's errors into the integration's own is the capability's job; the service then maps `GDriveAuthError` and `GDriveClientError` to `IntegrationError`. A token that cannot be loaded needs the same remedy, `workmain gdocs auth`, as a missing one.
  - The bad-date usage error stays exit 2.
  - An upload already done is not an error. It is an outcome of the result, rendered on stdout, exit 0 as today.
- **A partly failed `upload all` (F9).** Its result carries one outcome per artifact, and the error the service builds when any upload failed. That error is an `IntegrationError` when any failure came from Drive, and a `ServiceValidationError` otherwise. The command renders the summary, then raises it. This is #202's Q2 answer.
- **The question in `upload all` stays (F2(h), F11).** It is a decision the conversion keeps. The command asks it with `click.confirm` between use-case calls, so no use case prompts. Removing it is #115's, which waits on #254.
- **A failed record (F18).** The upload's result carries the §4.3 line as a warning, and `Renderer.report` prints it on stderr. This is #202's Q3 answer (`ReportView.warnings_field`). The EOD's `_completed` keeps relaying it.
- **A skipped duplicate is shown as skipped (F8).** The service reports what happened, so the `upload all` summary no longer shows a skip as an upload. The skip line stops promising an overwrite and says that `--force` uploads another copy. Like #202's Q5, these are corrections to wording; what the command decides does not change.
- **Dry run (F1).** Each command keeps its own dry-run reads: `notes` checks for a duplicate and counts the notes; `report` and `clockify` check that the staging file exists. Its auth check stays as well, as a non-interactive load (Q3). No Drive call or record is made, and the result is rendered with `dry_run=True`.
- **`status` (F7).** It is a use case that reads `get_recent_uploads(5)` through a unit of work. The auth state, token path and cached folders come from the integration. It shows the details only when authenticated, and Q3's answer changes what counts as authenticated.
- **`auth` (F6, F19).** It reads nothing from the database, so it calls a service function that takes no unit of work. The spec restates the first criterion of the issue for it. Login stays in `auth.py` as #317 left it. What it counts as already authenticated is Q5.
- **The sign-in URL (F21).** `login()` keeps printing it through the library's own prompt. §3.8 has a spec use the mechanism the library provides, and the alternative is building the authorization URL and the loopback server by hand. The spec records it in its Decision Log as the one line `gdocs auth` prints outside the renderer.
- **Fakes (F13).** `FakeUnitOfWork` gains `gdrive_uploads` with the methods the use cases call, and `FakeNotesRepository` gains `get_by_date`. Each method gets contract tests against the real repository in `tests/test_fake_unit_of_work.py`.
- **Tests (F12, F16).**
  - These are replaced: `test_07` to `test_09b`, by service tests of the markdown; `test_10`, `test_t23`, `test_t28` and the eight `TestGDocsAuthCommand` tests (F22), by end-to-end command tests; and `test_t18`, by a test at the dependency that writes the record.
  - `test_01` to `test_06` are untouched, and so are `TestGDriveAuth`, `test_t29` and `test_t30`. `TestGDriveAuth` gains tests for the two conversions to `GDriveAuthError`.
  - Each command test sets up its token, credentials and cache under `tmp_path`, using #317's `_patch_auth_paths` and `_seed_token` (F23) and doing the same for `CACHE_PATH`. It replaces Drive at the integration's edge, as `tests/test_meetings_condense.py` replaces the provider. Nothing between the command and the use case is replaced.
  - The spec restates the issue's fourth criterion in §6.2's per-path form, and says the issue body needs the edit (§1.2).

### Q1 — How a use case calls Drive and records the upload (F3, F15)

#### Option A — the caller passes a Drive dependency, which uploads and records

- **Approach:**
  - The service module defines a Drive archive dependency. The command builds it from the integration's client and passes it in. Its upload method places the file in the period folder and uploads it. It then records the upload in a `record_scope()` it opens itself, the same way `_record_upload` does today. A record failure comes back as the §4.3 warning, not as an exception.
  - The use case, `upload(uow, archive, artifact, on_date, force)`, enters its unit of work and reads. It checks for a duplicate and, for notes, builds the markdown. It writes the staging file, calls the archive while its unit of work holds no write, and returns the outcome.
  - A service test passes a fake archive that records nothing. The record is tested at the archive, with a `record_scope()` spy and a read through `db_session` (§6.2).
- **Pros:** This is §4.1's sentence and Ray's #258 Q5 answer, word for word. There is one use-case call per upload. The command neither orders the Drive call against its record nor sees the record. Under F16 the archive is the edge a command test replaces.
- **Cons:** The archive is application-layer code that opens a scope itself, outside any unit of work. That is the form #258 Q5 chose for the outside-action record. It is the first such dependency, ahead of #262's AI one, so its shape sets the precedent.

#### Option B — the command orders three calls: plan, send, record

- **Approach:** A `plan_upload(uow, …)` use case reads and returns a plan. A service function with no unit of work sends the plan to Drive. A `record_upload(UnitOfWork(record=True), …)` use case writes the record, which is `apply_pull`'s form.
- **Pros:** Each part is small, and the record goes through a unit of work.
- **Cons:** The surface orders the outside action and its record, which #258 Q5 put in the dependency. Q5 set aside a caller passing a record-scope unit of work, because every caller then sees the record. The send function is a call from a surface that builds no unit of work, which the issue's first criterion rules out.

**Recommendation: A.** It is the form §4.1 states and Ray chose for #258. B uses a form Q5 set aside.

### Q2 — Which module owns Drive uploads (F14)

`docs/ARCHITECTURE.md` §2 names no service for what is uploaded to Drive. The only valid option is a new service module, because the decisions in F2 are application-layer decisions and no existing service covers Drive. The question is its name and its line in the map. Recommended: `workmain/services/gdrive_service.py` — "what is uploaded to Google Drive for a day, its duplicate check, the uploads and their records". The name matches `GDriveRepository`, `workmain/integrations/gdrive/` and the `capability-gdrive` label. The command group keeps its name, `gdocs`.

### Q3 — Whether #61 folds into this issue (F5)

Ray's decision of 20261014 is that every Drive auth failure exits 3. A `RefreshError` is one, and today it escapes uncaught (#61). The upload path also needs a credential load that never starts a login (F5). The work is in `workmain/integrations/gdrive/auth.py`:

- a non-interactive load that returns valid credentials, refreshing when it can, and otherwise raises `GDriveAuthError`, with `RefreshError` among the causes it converts;
- the interactive login left for `gdocs auth` alone.

The service turns `GDriveAuthError` into `IntegrationError`. #61's three criteria are a subset of that. Fold #61 into this issue, closing it with this one, or leave it open and do the work here anyway? Recommended: fold. The exit-3 decision cannot hold without it, and #61's only file is this one.

### Q4 — Whether the EOD Drive question stops naming auth (F10)

Once `upload all` exits non-zero when an upload fails (F9), an interactive EOD with a missing Clockify PDF asks `Not authenticated. Skip Drive upload? [Y/n]`. The policy is right: skip gives `COMPLETED`, decline gives `FAILED`. Only the words are wrong. The child's own `Error:` line, which reaches the terminal uncaptured, names the cause. The work is the question's wording in `_run_gdocs_step`, which becomes `Skip Drive upload? [Y/n]`, and the decline hint, which names `gdocs auth` only for exit 3. Bundle it here, or leave the wording? Recommended: bundle. This conversion makes the misleading case reachable, and the issue's seventh criterion already puts this call site in scope.

### Q5 — What `gdocs auth` counts as already authenticated (F20)

Issue #317 gave #207 what "authenticated" means for both `gdocs auth` and `gdocs status`. This issue's Q3 answer moved `status` to `get_credentials`, which refreshes. `gdocs auth` without `--reauth` still uses `is_authenticated()`, so it asks for a sign-in whenever the access token is over an hour old, although uploads refresh it silently. The only option that survives is the same definition for both: `gdocs auth` without `--reauth` returns early when `get_credentials` returns credentials, and logs in when it raises `GDriveAuthError`. Keeping `is_authenticated()` would leave two definitions of one fact, and `is_authenticated()` then has no caller and is deleted. It changes what `gdocs auth` decides, so the spec records it as a decision. Apply it?

## 5. Open questions

| Q | Question | Answer |
| --- | --- | --- |
| Q1 | A converted upload calls Drive and must record the upload in a scope of its own (§4.3). Should the command pass a Drive archive dependency that uploads and records, to one use case per upload (§4 Q1 Option A)? Or should the command order a plan use case, a send function with no unit of work, and a record use case on `UnitOfWork(record=True)` (Option B)? Recommended: A, the form §4.1 states and #258 Q5 chose. | Answered 20261201 (Ray): A. The command passes a Drive archive dependency that uploads and records the upload in its own `record_scope()`, with one use-case call per upload. #207 sets this form for outside calls; #262 (AI provider) and #281 (Clockify push) follow it rather than design their own. The spec states that, and a comment on #262 and #281 points them to it. |
| Q2 | `docs/ARCHITECTURE.md` §2 names no service for Drive uploads, and a new service module is the only valid home for F2's decisions. Should it be `workmain/services/gdrive_service.py`, owning what is uploaded to Google Drive for a day, its duplicate check, the uploads and their records? | Answered 20261201 (Ray): approved. `workmain/services/gdrive_service.py` owns what is uploaded to Google Drive for a day, its duplicate check, the uploads and their records. The command group keeps its name, `gdocs`. The service sits above `workmain/integrations/gdrive/`, which stays login and Drive API calls only. |
| Q3 | Ray's decision of 20261014 makes every Drive auth failure exit 3, and a `RefreshError` escapes uncaught today (#61). The upload path also needs a credential load that never starts a login. Should #61 fold into this issue, its criteria met by the new non-interactive load in `auth.py`? Or should #61 stay open while this issue does the same work? Recommended: fold. | Answered 20261201 (Ray): fold #61 in, and F7 with it. Once `auth.py` has a credential load that refreshes but never starts a login, `gdocs status` uses it in place of `is_authenticated()`. That changes what `status` decides, so the spec records it as a decision made 20261201, not one moved over unchanged. #61 closes with #207. Narrowed 20261201 (Ray): the split of the credential load from login moved to #317 (its design study, `DESIGN_GDOCS_AUTH_LOGIN.md`, Q2). #317 delivers a `get_credentials` that loads and refreshes but never logs in, and raises `GDriveAuthError` where a login is needed, plus a `login()` that only `gdocs auth` calls. This question now covers `RefreshError` (#61), the exit-3 mapping and F7. `gdocs auth`'s "already authenticated" check also stays here (#317 Q3). |
| Q4 | Once `upload all` exits non-zero on a failed upload, the interactive EOD asks `Not authenticated. Skip Drive upload?` whatever the cause, a missing Clockify PDF included. Should this issue reword the question to `Skip Drive upload?`, and name `gdocs auth` in the decline hint only for exit 3? Or should the wording stay? Recommended: reword here. | Answered 20261201 (Ray): reword. The question becomes `Skip Drive upload? [Y/n]`, and the decline message names `gdocs auth` only on exit 3. The issue's seventh criterion's tests cover each exit code. |
| Q5 | `gdocs auth` without `--reauth` decides "already authenticated" by `is_authenticated()`, which does not refresh, so it asks for a sign-in an hour after the last refresh while uploads still work (F20). #317 left this to #207. Should `gdocs auth` use the same definition as `status` under Q3, returning early when `get_credentials` returns credentials, with `is_authenticated()` deleted as it then has no caller? It is the only option that keeps one definition. | |

## 6. Disposition

- Promoted to: not yet. Q1–Q4 answered 20261201 (Ray). Q5 added at the re-read after #317, 20261201.
- Outside findings, decided 20261201 (Ray):
  - F6 becomes its own issue, done before #207, which it blocks. Its spec states whether it splits the credential load from login in `auth.py` or leaves that split to #207. Once it lands, this study re-reads `auth.py`, because F5 and Q3 describe it as it was at `6b34481`.
    - 20261201 (Ray): #317 splits the credential load from login, so Q3 is narrowed to `RefreshError`, the exit-3 mapping and F7 (Q3's answer).
  - F7 folds into #207 under Q3.
  - F8: `--force` stays on backdated EOD runs; `49bf8dd` (20260430) added it so that corrected files reach Drive on a re-run. The skip-message rewording stays in #207. Making `--force` replace the Drive file instead of adding a copy becomes its own `parked` issue.
- Superseded by: —
