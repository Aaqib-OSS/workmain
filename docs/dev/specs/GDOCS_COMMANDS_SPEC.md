# gdocs Commands on the Service Layer and the Output Module — Spec

**Status:** Draft

**Author:** Spanner

**Date:** 20261201

**Read at:** `9d705b9`

**Branch:** `feature/issue-207-gdocs-service` (base: `dev`, `docs/standards/2-git.md` §2.1)

**Target release:** set by `/closeout`

**Originating item:** Issue #207

**Design study:** `../design/DESIGN_GDOCS_COMMANDS.md`

---

## Decision Log

| Date | Source | Decision or finding | Resolution |
| --- | --- | --- | --- |
| 20261130 | Ray | Branch: `feature/*` from `dev`. The work converts six commands, adds a service, and changes the EOD step, so it has more than one root cause (`docs/standards/2-git.md` §2.1, §2.2). | Branch field |
| 20261201 | Ray | Design study Q1: Option A. The command passes a Drive archive dependency that uploads and records the upload in its own `record_scope()`, with one use-case call per upload. #207 sets this form for outside calls under `docs/standards/4-database.md` §4.1: #262 (AI provider) and #281 (Clockify push) follow it, not design their own. A comment on #262 and #281 points them here. | DR4, DR5 |
| 20261201 | Ray | Design study Q2: `workmain/services/gdrive_service.py` owns what is uploaded to Google Drive for a day, its duplicate check, the uploads and their records. The group keeps its name, `gdocs`. `workmain/integrations/gdrive/` stays login and Drive API calls only. | DR3; step 3 |
| 20261201 | Ray | Design study Q3, narrowed by #317's Q2: #61 folds in. `auth.py` converts a refused refresh to `GDriveAuthError`, and every Drive auth failure exits 3. F7 folds in: `gdocs status` decides "authenticated" by `get_credentials`, not `is_authenticated()`. That is a decision made 20261201, not one moved over unchanged. #61 closes with #207. | DR1, DR8 |
| 20261201 | Ray | Design study Q4: the EOD Drive question becomes `Skip Drive upload? [Y/n]`, and the decline message names `gdocs auth` only on exit 3. The seventh criterion's tests cover each exit code. | DR12; AC7.1 |
| 20261201 | Ray | Design study Q5: `gdocs auth` without `--reauth` returns early when `get_credentials` returns credentials, and logs in when it raises `GDriveAuthError`: one definition of "authenticated" for `auth` and `status`. It depends on DR1's conversion of `RefreshError` and an unloadable `token.json`; without it `gdocs auth` crashes on a revoked or corrupted token, the case it exists for. An end-to-end test runs `gdocs auth` without `--reauth` with each, reaching `login()`. `is_authenticated()` is deleted with its export in `workmain/integrations/gdrive/__init__.py`, checked by a search for the gdrive function, not the bare name. | DR1, DR9, DR11; AC1.3, AC4.1 |
| 20261201 | Spanner | DR1 also converts a `google.auth.exceptions.TransportError` from the refresh to `GDriveAuthError`. A refresh that cannot reach Google is a Drive auth failure in Ray's 20261014 sense, and today it escapes as `Error: TransportError` with exit 1. `status` shows the message as the reason it is not authenticated. | DR1 |
| 20261201 | Spanner | The archive records through a `UnitOfWork(record=True)` it builds itself. Its `__enter__` opens `record_scope()`, the scope Ray's Q1 answer names, and no repository is built outside a unit of work. The archive is the outside-call dependency, not a use case, so §4.1's "the caller builds the unit of work" does not bind it, as #258's Q5 placed the record with the dependency. | DR5 |
| 20261201 | Spanner | `upload all`'s question moves from `click.prompt` with a hand-checked answer to `click.confirm(..., default=True)` (`docs/standards/3-code.md` §3.8). Today any answer other than empty, `y` or `yes` stops; under `click.confirm`, `n` or `no` stops and any other answer is asked again. | DR10 |
| 20261201 | Spanner | `gdocs auth`'s two lines printed before the login (`gdocs.py:226-231`) are removed, and the wait time joins `auth.py`'s `_LOGIN_PROMPT`, which the library prints when the login starts. The command cannot render them through the `Renderer` before the service decides whether a login runs (DR9), and the library's prompt already says to open the URL and that WorkmAIn waits for the redirect. | DR9, DR11 |
| 20261201 | Spanner | `login()`'s sign-in URL is printed by `InstalledAppFlow.run_local_server`, not the `Renderer`: the URL exists only inside that blocking call. The mechanism set aside is building the authorization URL and the loopback server by hand, against `docs/standards/3-code.md` §3.8. This is the one line `gdocs auth` prints outside the renderer. | DR9 (design study F21) |
| 20261201 | Spanner | The issue's first criterion restated: `gdocs auth` reads no database, so it builds no unit of work. The issue body needs the edit at close-out (`docs/standards/1-workflow.md` §1.2). | AC1.1 |
| 20261201 | Spanner | The issue's fourth criterion restated in `docs/standards/6-testing.md` §6.2's form, one end-to-end test per path, which #285 wrote after the issue. "Nothing patched" becomes nothing patched between the command and the use case: Drive is replaced at `GDriveClient` and Google's refusal at `Credentials.refresh`, as `tests/test_meetings_condense.py` replaces the provider at its edge. The issue body needs the edit at close-out. | DR14; AC4.1 |
| 20261201 | Spanner | `gdrive_service` is not added to `workmain/services/__init__.py`'s imports and `__all__`. That listing is the known deficiency `docs/ARCHITECTURE.md` §3 records under #263, which new code never copies; `email_service`, `meetings_service` and `schedule_service` are not listed either. | DR3 |

---

## 1. Scope

**In scope:**

- `workmain/integrations/gdrive/auth.py`: `get_credentials` raises `GDriveAuthError` for every failure (DR1); the login prompt names the wait (DR11); `is_authenticated()` is deleted (DR11).
- `workmain/integrations/gdrive/__init__.py`: the `is_authenticated` import and `__all__` entry are deleted (DR11). Nothing else in it changes.
- `workmain/services/gdrive_service.py` (new): the Drive archive, the use cases, the auth and status functions, and their result types (DR2–DR9).
- `docs/ARCHITECTURE.md` §2 Application: one line for `workmain/services/gdrive_service.py` (DR3).
- `workmain/cli/commands/gdocs.py`: the six commands converted (DR10).
- `workmain/workflows/eod_workflow.py`: `_run_gdocs_step`'s question and decline message (DR12).
- `tests/mocks/fake_unit_of_work.py`: `FakeGDriveRepository`, and `FakeNotesRepository.get_by_date` (DR13).
- Tests: `tests/test_fake_unit_of_work.py`, `tests/test_gdrive_service.py` (new), `tests/test_gdrive.py`, `tests/test_eod_workflow.py` (DR13–DR15).
- The results artifact, `docs/dev/results/GDOCS_COMMANDS_RESULTS.md`.

**Out of scope:**

- `--force` adding a second Drive copy instead of replacing: #318 (`parked`). The skip line's wording changes here (DR6).
- `upload all`'s question in the child process, and the EOD running the CLI: #115 and #254. The question stays (DR10).
- `GDriveRepository.get_uploads_for_date`, `get_uploads_by_type` and `tests/test_gdrive.py::TestGDriveRepository::test_04_get_uploads_for_date`: #230.
- Which date forms every command accepts: #140. `DateParamType` is used as it is.
- `GDriveClient` and `cache.py`, which are unchanged. `client.get_root_folder_id` keeps reading `GDRIVE_TIMECARDS_ROOT` itself.
- `workmain/integrations/gdrive/__init__.py`'s other re-exports: #263.
- `tests/test_gdrive.py`'s `TestGDriveRepository`, `TestGDriveCache` and `TestGDriveAuth` tests, except DR1's added tests.
- The EOD steps other than `_run_gdocs_step`, and the Slack EOD's handling of a child's question (#37).

## 2. Verified current state

Read on this branch at `9d705b9`, whose application and test files equal `dev` `013bc8b` (#317 merged). Line numbers are at `9d705b9`.

| Claim | Evidence (file:line, symbol) |
| --- | --- |
| The six commands are `gdocs auth`, `gdocs status`, `gdocs upload notes`, `report`, `clockify` and `all`, in two `click.group()`s that are not `WorkmAInGroup`. | `workmain/cli/commands/gdocs.py:178-179`, `199-202`, `259-260`, `323-324`, `329-336`, `420-427`, `506-513`, `589-597` |
| Each upload checks for a duplicate, calls Drive and records the upload inside one open `session_scope()`; `_record_upload` opens a `record_scope()` inside it. | `gdocs.py:361-408`, `471-494`, `554-577`, `58-81` |
| Exit codes today: missing `GDRIVE_TIMECARDS_ROOT` 1 on stdout; `GDriveAuthError` 1 on stdout; Drive API error 1 on stdout; missing staging report or PDF 1 on stdout; already uploaded 0; bad `--date` 2 (`click.BadParameter` in the body); `upload all` 0 whatever its uploads did. | `gdocs.py:96-104`, `108-123`, `126-133`, `237-239`, `250-252`, `415-417`, `462-467`, `501-503`, `545-550`, `584-586`, `84-93`, `619-629`, `688` |
| `upload all` runs the three uploads through `ctx.invoke`, detects a failure by catching `SystemExit`, and asks `click.prompt("Continue with remaining uploads? [Y/n]", default="Y")` after a failed notes or report upload. | `gdocs.py:619-629`, `635-639`, `644-651`, `657-661`, `666-673`, `679-683` |
| The decisions the use cases take over unchanged are the design study's F2 (a)–(h) and F1's dry-run reads, re-checked at `9d705b9`. | `gdocs.py:136-171` (`_format_notes_markdown`), `351-412`, `444-498`, `530-581`; `workmain/database/repositories/notes_repo.py:125-155` `get_by_date`; `workmain/integrations/gdrive/client.py:103-155` |
| `get_credentials` raises `GDriveAuthError` for missing client secrets, a missing token, and a token neither valid nor refreshable. It lets `RefreshError` and the refresh's `TransportError` propagate from `creds.refresh`, and `ValueError` (with `json.JSONDecodeError`, a subclass) from `Credentials.from_authorized_user_file`. | `workmain/integrations/gdrive/auth.py:66-106`; probe 20261201: an unparseable file raises `json.decoder.JSONDecodeError`, a file missing required keys raises `ValueError` |
| `login()` raises `GDriveAuthError` on a missing client secrets file, a timeout and a refused sign-in. `_LOGIN_PROMPT` does not state the wait. | `auth.py:109-146`, `32-36` |
| Call sites of `is_authenticated` from `workmain.integrations.gdrive`, found by `git grep -n is_authenticated -- workmain tests scripts automation` and each hit read for what it calls. No `getattr` of it: `git grep -nE 'getattr\([^)]*is_authenticated'` returns nothing. | `gdocs.py:38` (import), `219`, `271`; `workmain/integrations/gdrive/__init__.py:12`, `20`; `tests/test_gdrive.py:246`, `573`, `594`, `613` (patches of `gdocs.is_authenticated`). The other hits are `workmain/integrations/slack/auth.py:48`, its callers `workmain/cli/commands/slack.py:226`, `391` and `tests/test_slack.py:43`, `212-221`, and `workmain/integrations/outlook/client.py:109`, `OutlookClient.is_authenticated`: other functions. |
| Call sites of `get_credentials` and `get_service` in the application are `gdocs.py` alone. | `git grep -n -e get_credentials -e get_service -- workmain scripts automation`: `gdocs.py:36-37`, `117`, `129`, `235`, and `auth.py` itself |
| `googleapiclient.discovery.build("drive", "v3", credentials=...)` makes no network call: it reads its bundled discovery document. | probe 20261201: `build` succeeded with every socket connection refused |
| The only reader of a gdocs exit code is the EOD Drive step, which runs `gdocs upload all --date YYYYMMDD`, with `--force` when backdated. Interactive: output not captured, any non-zero exit asks `Not authenticated. Skip Drive upload? [Y/n]` (yes `COMPLETED`, no prints `Run 'workmain gdocs auth' then retry eod` and returns `FAILED`). Non-interactive: `FAILED` with `failure_message`. | `git grep -n gdocs -- workmain scripts automation`; `workmain/workflows/eod_workflow.py:1185-1237`; `workmain/utils/self_invoke.py:77-88`, `100-138` |
| `UnitOfWork.REPOSITORIES` holds `gdrive_uploads` (`GDriveRepository`) and `notes`. `FakeUnitOfWork.REPOSITORIES` holds no `gdrive_uploads`, and `FakeNotesRepository` has `create` and `get_by_id` only. `TestFakeParity` compares each fake's public methods with the real repository's by `inspect.signature(..., eval_str=True)`. | `workmain/services/unit_of_work.py:56-69`; `tests/mocks/fake_unit_of_work.py:317-370`, `709-716`; `tests/test_fake_unit_of_work.py:240-256` |
| `GDriveRepository.already_uploaded` matches filename, date and type; `get_recent_uploads(limit)` orders by `created_at` descending. `GDriveUpload.created_at` defaults to aware UTC. `NotesRepository.get_by_date` filters on `created_date`, applies `include_tags` (overlap) and `exclude_tags` (none of), and orders by `created_at`. | `workmain/database/repositories/gdrive_repository.py:101-142`; `workmain/database/models.py:512`; `notes_repo.py:125-155` |
| `ReportView` carries `warnings_field` and `totals_when_empty`; `Renderer.report` prints the title, the totals and each section with rows, then the warnings on stderr, and leads with `[DRY RUN]` under `dry_run`. `RecordView` has no warnings. `WorkmAInGroup` exits 1 for `ServiceValidationError` and 3 for `IntegrationError`. | `workmain/cli/output.py:97-115`, `333-374`, `436-468` |
| Tests that reach the commands or their helpers: `TestNotesMarkdown` (4), `TestGDocsCLI::test_10_upload_all_dry_run` (`xfail`), `TestDriveUploadRecord` (3) and `TestGDocsAuthCommand` (8). `TestGDriveAuth` (7) tests `auth.py`. `TestRecordFailureReachesTheOperator` drives `_run_gdocs_step` with exit 0 only. | `pytest --collect-only -q tests/test_gdrive.py`; `tests/test_eod_workflow.py:1635-1650` |
| #317's helpers `_patch_auth_paths` and `_seed_token` put `CREDENTIALS_PATH` and `TOKEN_PATH` under `tmp_path` and write a token with every key google-auth requires. | `tests/test_gdrive.py:344-373` |
| Baseline: `python3 automation/architecture_check.py` prints `New findings: 0`; `python3 automation/session_param_check.py workmain/cli/commands/gdocs.py` exits 0; a bare `pytest` gives 1895 passed, 0 failed, 0 skipped, with 1 xfailed and 3 xpassed. | Run 20261201 on `9d705b9` |

## 3. Design rules

### Integration (`workmain/integrations/gdrive/auth.py`)

- **DR1 — `get_credentials` raises `GDriveAuthError` for every failure.** In addition to today's three cases: a `token.json` that `Credentials.from_authorized_user_file` cannot load (`ValueError`, which covers `json.JSONDecodeError`), a refresh Google refuses (`google.auth.exceptions.RefreshError`, #61), and a refresh that cannot reach Google (`google.auth.exceptions.TransportError`). Each is raised `from` the original, with a message naming what failed and `Run: workmain gdocs auth` where a login is the remedy. A failure leaves `token.json` as it was. `get_service` and `login()` are unchanged. The module and function docstrings say so.

### Service (`workmain/services/gdrive_service.py`)

- **DR2 — The module.** Its docstring states what it owns (DR3), the form of the outside call (DR4), and that no function in it prints or asks. It takes no session anywhere: `python3 automation/session_param_check.py workmain/services/gdrive_service.py` exits 0. It holds the staging folders as module constants, `NOTES_DIR`, `REPORTS_DIR` and `CLOCKIFY_DIR`, under the repository's `staging/`, as `email_service` and `clockify_service` hold theirs.
- **DR3 — Owner.** `docs/ARCHITECTURE.md` §2 Application gains, after `workmain/services/email_service.py`: "`workmain/services/gdrive_service.py` — what is uploaded to Google Drive for a day, its duplicate check, the uploads and their records." The module is not listed in `workmain/services/__init__.py` (Decision Log, #263).
- **DR4 — The outside call.** A use case that calls Drive receives a `DriveArchive` from its caller. It reads inside its unit of work, leaves the `with uow:` block, and only then writes the staging file and calls the archive, so its unit of work holds nothing open during the call (`docs/standards/4-database.md` §4.1). The archive makes the §4.3 record. This is the form #262 and #281 follow (Decision Log, Q1).
- **DR5 — `DriveArchive`.** A public class: `DriveArchive(client: GDriveClient, root_name: str)`, with the attribute `root_name` and one public method, `upload(artifact: str, on_date: date, local_path: Path) -> ArchivedFile`.
  - It calls `client.ensure_period_structure(<YYYYMM>)` and `client.upload_file(...)` into the artifact's subfolder, with today's MIME types (`text/markdown` for notes and report, `application/pdf` for Clockify). A `GDriveClientError` is raised as `IntegrationError` from it.
  - Then it records the upload with `uow.gdrive_uploads.record_upload(...)` inside `with UnitOfWork(record=True) as uow:`, a unit of work it builds itself, with today's fields (`local_path` as `str`, the file and folder ids, filename, type, date).
  - A record that fails is caught (any `Exception`). The method then returns, with the failure as `ArchivedFile.warning`, the §4.3 line in today's words: `Uploaded <filename> to Drive (file id <id>), but recording the upload failed: <error>. A later upload of this file will not be recognised as a duplicate.` Otherwise `warning` is `None`.
  - `ArchivedFile` is a frozen dataclass: `drive_file_id: str`, `folder: str` (`<root_name>/<YYYYMM>/<subfolder>/`), `warning: Optional[str]`.
- **DR6 — `upload(uow, archive, artifact, on_date, force, dry_run) -> UploadResult`.** A use case, one per artifact. `artifact` is `'notes'`, `'report'` or `'clockify'`, the `gdrive_uploads.upload_type` values. Its decisions are today's (design study F1, F2):
  - **notes:** unless `force`, a duplicate (`uow.gdrive_uploads.already_uploaded`) returns outcome `already uploaded`. Then it reads `uow.notes.get_by_date(on_date)`. Under `dry_run` it returns outcome `dry run` with the note count. Otherwise it builds the markdown exactly as `_format_notes_markdown` does today, writes it to `NOTES_DIR / Daily_Notes_YYYYMMDD.md` (creating the folder), and uploads it.
  - **report** and **clockify:** under `dry_run` it returns outcome `dry run`, with whether the staging file exists. A missing staging file raises `ServiceValidationError` with today's message and hint (`workmain reports save daily_internal`, `workmain clockify report save daily`). Unless `force`, a duplicate returns `already uploaded`. Otherwise it uploads `REPORTS_DIR / daily_internal_YYYY-MM-DD.md` or `CLOCKIFY_DIR / Clockify_YYYYMMDD.pdf`.
  - An upload returns outcome `uploaded`, with the archive's file id, and its warning in `warnings`.
  - `UploadResult` is a frozen dataclass: `filters` (`(("date", on_date),)`), `upload` (an `Upload`), `warnings: Tuple[str, ...]`. `Upload` is a frozen dataclass: `artifact`, `filename`, `destination` (`<root_name>/<YYYYMM>/<subfolder>/`), `outcome`, `staging_path: str`, `note_count: Optional[int]` (notes dry run only), `file_found: Optional[bool]` (report and Clockify dry run only), `drive_file_id: Optional[str]`, `hint: Optional[str]`.
  - The `already uploaded` hint says `--force uploads another copy`; it no longer promises an overwrite (design study F8). A `dry run` of a missing file carries today's hint naming the command that makes it.
- **DR7 — `upload all`'s result.** `ARTIFACTS = ('notes', 'report', 'clockify')`, the order. `UploadAttempt` is a frozen dataclass: `artifact`, `result: Optional[UploadResult]`, `error: Optional[Exception]`. `summarise(on_date, attempts) -> UploadsResult` builds the summary from the attempts the command made:
  - one row per artifact in `ARTIFACTS` order: its outcome (`uploaded`, `already uploaded`, `dry run`, `failed` with the error's message, or `not reached` for an artifact with no attempt), filename and destination;
  - totals: uploaded, already uploaded, failed, not reached;
  - every attempt's warnings, in order;
  - `error`: `None` when nothing failed. Otherwise an `IntegrationError` when any failure was an `IntegrationError`, else a `ServiceValidationError`, with the message `<n> of 3 Drive uploads failed`, as #202's Q2 answer builds a partial failure's error.
  - `UploadsResult` is a frozen dataclass: `filters`, `totals` (`UploadTotals`), `uploads` (a `Page` of `UploadRow`), `warnings`, `error`.
- **DR8 — `open_archive() -> DriveArchive`.** Not a use case: it reads no database. A missing or blank `GDRIVE_TIMECARDS_ROOT` raises `ServiceValidationError` (`GDRIVE_TIMECARDS_ROOT is not set. Add it to your .env file.`). It builds `DriveArchive(GDriveClient(get_service()), root_name)`. A `GDriveAuthError` is raised as `IntegrationError` with its message.
- **DR9 — Auth and status.**
  - `authenticate(reauth: bool) -> AuthResult`, not a use case. It requires `GDRIVE_TIMECARDS_ROOT` as DR8 does. Without `reauth` it calls `get_credentials()`; on success it returns outcome `already authenticated` and touches Drive no further. Otherwise, or with `reauth`, it calls `login()`, then builds the client and calls `ensure_period_structure` for the current month, returning outcome `logged in`, the period and the folder ids. `GDriveAuthError` is raised as `IntegrationError`, and `GDriveClientError` too. `login()` prints its own prompt (Decision Log). `AuthResult` is a frozen dataclass: `filters` (empty), `auth` (outcome, `period: Optional[str]`), `folders` (a `Page` of `FolderRow`: name, folder id).
  - `get_status(uow) -> DriveStatus`, a use case. It reads `GDRIVE_TIMECARDS_ROOT` (`None` when unset). It counts as authenticated when `get_credentials()` returns credentials, and otherwise keeps the `GDriveAuthError` message as the reason (Decision Log, Q3). Only when authenticated does it fill the token path, the cached folders (`cache.load_cache()`, one row per period and subfolder, sorted by period) and `uow.gdrive_uploads.get_recent_uploads(limit=5)` as rows of plain values. `DriveStatus` is a frozen dataclass: `filters` (empty), `state` (authenticated, reason, token path, root name, and a next step `Run: workmain gdocs auth` when not authenticated), `folders` (a `Page`), `recent` (a `Page`).

### Command (`workmain/cli/commands/gdocs.py`)

- **DR10 — The commands parse, call and render** (`docs/standards/5-cli.md` §5.6).
  - `gdocs` and `gdocs upload` are declared `cls=WorkmAInGroup`. Each `--date` takes `DateParamType()`, default today. Help texts and examples are unchanged except as DR11 states.
  - The views are module constants: one `ReportView` for a single upload (`totals_field="upload"`, no sections, `warnings_field="warnings"`, `totals_when_empty=True`), one for `upload all` (totals and the `uploads` section, `warnings_field="warnings"`), one for `auth` and one for `status`.
  - `upload notes`, `report` and `clockify`: `archive = gdrive_service.open_archive()`, then `result = gdrive_service.upload(UnitOfWork(), archive, <artifact>, date, force, dry_run)`, then `renderer.report(UPLOAD, result, dry_run=dry_run)`.
  - `upload all`: one `open_archive()`. For each artifact in `ARTIFACTS`, it calls `upload` with a new `UnitOfWork()`. It catches `ServiceValidationError` and `IntegrationError` from that call alone, as a failed attempt. After a failed attempt with artifacts left, it asks `click.confirm("Continue with remaining uploads?", default=True)` and stops on no. Then it calls `summarise`, renders with `dry_run=dry_run`, and raises the result's `error` when set.
  - `auth`: `renderer.report(AUTH, gdrive_service.authenticate(reauth))`. `status`: `renderer.report(STATUS, gdrive_service.get_status(UnitOfWork()))`.
  - The module imports no `rich`, `sys`, `os`, `get_db`, repository or integration module. Every helper in it today is deleted: `_record_upload`, `_parse_date_arg`, `_require_env_root`, `_require_auth`, `_get_client`, `_format_notes_markdown`, `_print_summary`, `console` and `err_console`.
- **DR11 — Text and deletions that follow.**
  - `is_authenticated()` is deleted from `auth.py`, with its import and `__all__` entry in `workmain/integrations/gdrive/__init__.py`.
  - `_LOGIN_PROMPT` names the wait: its last line becomes `Waiting up to {minutes} minutes for Google's redirect to localhost...`, with the minutes from `LOGIN_TIMEOUT_SECONDS`.
  - `gdocs auth`'s help keeps its first three sentences, and its fourth becomes `Reuses the saved token, refreshing it if needed, unless --reauth is passed.`
  - `upload all`'s help says that after a failed upload it asks whether to continue, and that it exits non-zero when any upload failed.

### EOD (`workmain/workflows/eod_workflow.py`)

- **DR12 — `_run_gdocs_step`.** Only the interactive non-zero branch changes. Each line keeps today's two-space indent. The question becomes `Skip Drive upload? [Y/n]`. On a decline, it prints `Run 'workmain gdocs auth' then retry eod` only when the exit code is 3, and otherwise `Fix the error above, then retry eod`. The `FAILED` result and its error, `Drive upload declined by user`, are unchanged, as are the non-interactive and timeout branches and the dry run. Every exit code the converted command produces (0, 1, 3) reaches a branch: 0 completes; 1 and 3 ask interactively and fail unattended.

### Tests

- **DR13 — Fakes.** `FakeGDriveRepository(store)` in `tests/mocks/fake_unit_of_work.py`, registered as `'gdrive_uploads'`, with `already_uploaded`, `get_recent_uploads` and `record_upload`, each with the real signature. Its docstring states the `gdrive_uploads` row: `id`, `local_path`, `drive_file_id`, `drive_folder_id`, `filename`, `upload_type`, `upload_date`, `created_at` (aware UTC, as the model's default). `record_upload` writes `created_at` the same way. `get_recent_uploads` orders by `created_at`, newest first; SQL leaves ties unordered, so no test asserts the order of tied rows. `FakeNotesRepository.get_by_date(target_date, include_tags=None, exclude_tags=None)` returns notes whose derived `created_date` is the date, keeps those sharing a tag with `include_tags` and drops those holding any of `exclude_tags`, ordered by `created_at`. `TestGDriveContract` and new `TestNotesContract` tests in `tests/test_fake_unit_of_work.py`, parametrized over `real` and `fake`, cover each method and each named behaviour.
- **DR14 — Command tests.** In `tests/test_gdrive.py`, one end-to-end test per path (`docs/standards/6-testing.md` §6.2), each run as `CliRunner(mix_stderr=False).invoke(gdocs, args, obj=recording_renderer)` against the test database, asserting the exit code, the values the renderer received, and the `gdrive_uploads` rows read back after `db_session.expunge_all()`.
  - **Setup, never under the real `~/.workmain/`:** `_patch_auth_paths` and a valid or expired `_seed_token` (#317's helpers); `cache.CACHE_PATH`, `NOTES_DIR`, `REPORTS_DIR` and `CLOCKIFY_DIR` set under `tmp_path` with `monkeypatch.setattr`; `GDRIVE_TIMECARDS_ROOT` set to an invented value with `monkeypatch.setenv`.
  - **Edges replaced, nothing between the command and the use case:** `workmain.services.gdrive_service.GDriveClient`, an `autospec` of the real class whose instance returns invented folder and file ids; for the revoked-token test, `google.oauth2.credentials.Credentials.refresh` raising `RefreshError`; for login, `workmain.integrations.gdrive.auth.InstalledAppFlow`, an `autospec` of the real class as #317's tests build it.
  - **The paths:**
    - `upload notes`, `report`, `clockify`: two each. With `--force` over an existing record for the date, the upload is made, recorded, and rendered. With `--dry-run`, `renderer.report` gets `dry_run=True`, no client method is called, and no row is written.
    - `upload all`: four. All three uploaded. The report's staging file missing, question answered `y`: the Clockify upload is made, the summary shows the report failed, and the exit is 1. The same, answered `n`: Clockify is `not reached` and the exit is 1. With `--dry-run`: no client method is called.
    - `status`: one, authenticated, with a seeded upload among the recent rows.
    - `auth`: five. A valid token without `--reauth`: outcome `already authenticated`, no login. `--reauth` with a valid token: login, then the folders. Without `--reauth`, a revoked refresh token, and then a `token.json` that cannot be loaded: each reaches `login()` (Decision Log, Q5). No token: login.
  - Error exits are tested at the service, and their wiring by `tests/test_output.py::TestWiring` (`docs/standards/6-testing.md` §6.2, Behaviour), except the `upload all` exits above, which are paths through the command's own code.
  - These are replaced, and step 4's table pairs each with its replacement: `TestNotesMarkdown` (4) by `tests/test_gdrive_service.py`'s markdown tests; `TestGDocsCLI::test_10_upload_all_dry_run` by the `upload all --dry-run` test; `TestDriveUploadRecord::test_t18` by DR15's archive record test; `test_t23` and `test_t28` by the archive's record-failure test and the `upload all` render of a warning; `TestGDocsAuthCommand` (8) by the `auth` tests above and the service tests of `open_archive`. `TestGDriveAuth` stays and gains DR1's tests.
- **DR15 — Service tests**, in `tests/test_gdrive_service.py`.
  - `upload`, `summarise` and `get_status` with `fake_uow`, seeded in DR13's shapes, and an `autospec` of `DriveArchive` that records nothing. Each test asserts the result's fields or the exception. `upload` has one test per decision in DR6, including a markdown test for each of `TestNotesMarkdown`'s four cases.
  - `DriveArchive.upload` on the test database: a spy on `DatabaseConnection.record_scope` shows it opened one, and the row is read through `db_session` (`docs/standards/6-testing.md` §6.2, outside-action record). A record that fails returns the warning and no exception. A `GDriveClientError` is raised as `IntegrationError` and writes no row.
  - `open_archive` and `authenticate` with the `auth.py` functions they call replaced by `autospec`s, covering each branch of DR8 and DR9.
- **DR16 — EOD tests.** `tests/test_eod_workflow.py` gains `TestGDocsCallSite`, driving `_run_gdocs_step` with `run_workmain` patched to return each code: 1 and 3, each interactive answered yes (`COMPLETED`), interactive declined (`FAILED`, and the decline line for that code), and non-interactive (`FAILED`, the stderr in `error`).

Anything an implementer meets that these rules do not decide is a departure: `.claude/skills/session-start/SKILL.md` § Role 3.

## 4. Steps

| Step | Deliverable | Files |
| --- | --- | --- |
| 1 | DR1: `get_credentials` raises `GDriveAuthError` for an unloadable token, a refused refresh and an unreachable refresh, `from` the original, leaving `token.json` unchanged. `TestGDriveAuth` gains one test for each. | `workmain/integrations/gdrive/auth.py`, `tests/test_gdrive.py` |
| 2 | DR13: the fakes and their contract tests. | `tests/mocks/fake_unit_of_work.py`, `tests/test_fake_unit_of_work.py` |
| 3 | DR2–DR9: `gdrive_service` with its result types, and DR15's service tests. DR3's map line. Nothing calls the module yet. | `workmain/services/gdrive_service.py`, `tests/test_gdrive_service.py`, `docs/ARCHITECTURE.md` |
| 4 | DR10, DR11, DR14: the six commands converted; `is_authenticated` and its export deleted; `_LOGIN_PROMPT` and the help texts. The replaced tests deleted and DR14's tests added. The results artifact's replacement table is drafted from DR14's list. | `workmain/cli/commands/gdocs.py`, `workmain/integrations/gdrive/auth.py`, `workmain/integrations/gdrive/__init__.py`, `tests/test_gdrive.py` |
| 5 | DR12 and DR16: the EOD question and decline message, and `TestGDocsCallSite`. | `workmain/workflows/eod_workflow.py`, `tests/test_eod_workflow.py` |
| 6 | The results artifact: every criterion checked against the delivered code, the tables AC1.1, AC3.1, AC4.1, AC5.1 and AC7.1 name, and the suite counts. | `docs/dev/results/GDOCS_COMMANDS_RESULTS.md` |

Each step ends with a commit and leaves the suite green (`docs/standards/1-workflow.md` §1.2). Step 4 changes the exit codes the EOD reads, which step 5's wording follows; the EOD's existing branches handle every code in between (DR12).

### Authorization points

None.

## 5. Acceptance criteria

| AC | Criterion | How it is checked |
| --- | --- | --- |
| AC1.1 | No gdocs command opens a session, constructs a repository or queries; each command that reads the database builds a `UnitOfWork` and passes it to a use case in `workmain/services/gdrive_service.py`, and `gdocs auth`, which reads none, calls a service function. Each hands the result to the `Renderer`. | `git grep -n -e 'get_session(' -e 'Repository(' -e '_repository(' -e '.query(' -e session_scope -e record_scope -e get_db -- workmain/cli/commands/gdocs.py` returning nothing; `python3 automation/session_param_check.py workmain/services/gdrive_service.py` exiting 0; and a stated reading by Ray of the results artifact's table of each command and the service functions it calls. |
| AC1.2 | `workmain/services/gdrive_service.py` has an owner in the map, and the map check finds nothing new. | `grep -n 'workmain/services/gdrive_service.py' docs/ARCHITECTURE.md` returning one line; `python3 automation/architecture_check.py` printing `New findings: 0`. |
| AC1.3 | `gdocs auth` and `gdocs status` decide "authenticated" by `get_credentials` alone, and the gdrive `is_authenticated` no longer exists. | `git grep -n is_authenticated -- workmain/integrations/gdrive workmain/cli/commands/gdocs.py workmain/services tests/test_gdrive.py tests/test_gdrive_service.py` returning nothing, and `git grep -n -e 'gdrive_auth.is_authenticated' -e 'gdrive.auth.is_authenticated' -e 'gdocs.is_authenticated' -- workmain tests scripts automation` returning nothing. The Slack and Outlook functions of the same name are other functions and are not searched for. |
| AC1.4 | Every Drive auth failure an upload meets exits 3 with one `Error:` line on stderr: no client secrets, no token, a token that cannot be loaded, a refresh Google refuses, a refresh that cannot reach Google. | `pytest tests/test_gdrive.py::TestGDriveAuth tests/test_gdrive_service.py` passing, with a `TestGDriveAuth` test for each of the three cases DR1 adds and an `open_archive` test raising `IntegrationError` from `GDriveAuthError`; `tests/test_output.py::TestWiring::test_integration_error_exits_3_with_one_error_line` passing. |
| AC2.1 | Nothing in `workmain/cli/commands/gdocs.py` prints except through `workmain/cli/output.py`. | `git grep -nE -e '\brich\b' -e 'click\.echo' -e 'console\.' -e '\bprint\(' -- workmain/cli/commands/gdocs.py` returning nothing. |
| AC3.1 | Every function `gdrive_service` adds is tested at the service, calling it directly with a fake unit of work, or for `DriveArchive.upload` on the test database with a `record_scope()` spy, and asserting its result, its rows or the exception. | `pytest tests/test_gdrive_service.py tests/test_fake_unit_of_work.py` passing, and a stated reading by Ray of the results artifact's table pairing each public function and method with its tests. |
| AC4.1 | Each gdocs command has one end-to-end test per path through it (DR14), run through `CliRunner` against the test database with the recording renderer and nothing replaced between the command and the use case, asserting the exit code, the values the renderer received and the rows read back; none reads anything under the real `~/.workmain/`. This includes `gdocs auth` without `--reauth` reaching `login()` with a revoked refresh token and with an unloadable `token.json`. | `pytest tests/test_gdrive.py` passing with `HOME` set to an empty directory, and a stated reading by Ray of the results artifact's table pairing each command and path with its test. |
| AC5.1 | Every earlier test of the gdocs commands is replaced by a test above, and none is left `xfail`. | `git grep -n -e 'xfail(reason="#207")' -e _format_notes_markdown -e _record_upload -e TestGDocsAuthCommand -e TestGDocsCLI -- tests` returning nothing, and a stated reading by Ray of the results artifact's table of each earlier test and its replacement. |
| AC6.1 | The full suite passes. | `pytest` reporting 0 failed. |
| AC7.1 | The EOD Drive step handles every exit code and output stream the converted `gdocs upload all` produces, through the `run_workmain` entry path: exit 1 and exit 3 each ask `Skip Drive upload? [Y/n]` interactively and fail unattended with stderr in the error, and a decline names `gdocs auth` only for exit 3. `CliRunner` is AC4.1's path. | `pytest tests/test_eod_workflow.py::TestGDocsCallSite tests/test_eod_workflow.py::TestRecordFailureReachesTheOperator` passing, and a stated reading by Ray of the results artifact's call-site table: each exit code and stream of `gdocs upload all`, before and after, and the branch of `_run_gdocs_step` it reaches. |

AC1.1 and AC4.1 restate the issue's first and fourth criteria (Decision Log); AC1.2–AC1.4 map to the first, for the owner, Q5 and Ray's exit-3 decision the issue records. The issue body needs those two edits at close-out.

## 6. Test plan

- **Baseline before this work:** 1895 passed, 0 failed, 0 skipped (1 xfailed, 3 xpassed), from a bare `pytest` at `9d705b9`.
- **Expected after:** 0 failed, 0 skipped, and no `xfail` naming #207. The passed count is recorded at step 6 from the run, with the test files' counts.
- **Test files:**
  - `tests/test_gdrive.py`: `TestGDriveAuth` gains DR1's three tests; the command classes of DR14 replace `TestNotesMarkdown`, `TestGDocsCLI`, `TestDriveUploadRecord` and `TestGDocsAuthCommand`. `TestGDriveRepository` and `TestGDriveCache` are unchanged.
  - `tests/test_gdrive_service.py` (new): DR15.
  - `tests/test_fake_unit_of_work.py`: `TestGDriveContract` and the `get_by_date` tests in `TestNotesContract` (DR13).
  - `tests/test_eod_workflow.py`: `TestGDocsCallSite` (DR16).

## 7. Risks and rollback

- **The EOD's Drive step now fails when an upload fails.** A missing Clockify PDF that the EOD used to report as `✓ All files uploaded` now exits 1, and the interactive EOD asks to skip. That is the intended change (design study F9). Rollback: revert step 4, which restores the old exit, and step 5, which only rewords.
- **`gdocs status` refreshes the token.** It may rewrite `token.json` (design study F24), as every upload already does.
- **A refresh that cannot reach Google now exits 3, not 1.** The EOD treats 1 and 3 alike unattended, and step 5's decline line names `gdocs auth` for it, which only helps when the cause is the token; the `Error:` line above names the cause.
- **`upload all`'s question accepts fewer answers.** An answer `click.confirm` does not know is asked again instead of read as no (Decision Log).
- Each step is one commit, reverted on its own. Step 3 adds a module nothing calls until step 4. Step 1's conversion is safe to keep alone: today's callers already catch `GDriveAuthError`.
