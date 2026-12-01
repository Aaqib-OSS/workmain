# gdocs Commands on the Service Layer and the Output Module — Implementation Results

**Status:** Shipped

**Author:** Anvil

**Date:** 20261201

**Spec:** `../specs/GDOCS_COMMANDS_SPEC.md`

**Released as:** v1.65.0 (tag `v1.65.0`)

---

## 1. Summary

Complete. All six steps shipped as the spec states them, one commit each.

- **The six gdocs commands** now parse, call `workmain/services/gdrive_service.py`, and render through the `Renderer`. Each upload is handed a `DriveArchive`, which records the upload in a `UnitOfWork(record=True)` of its own. `upload all` renders each attempt as it completes and exits non-zero when any upload failed.
- **Drive auth:**
  - `get_credentials` raises `GDriveAuthError` for every failure, which folds in #61.
  - Its two new subclasses keep a missing `credentials.json` at exit 1 and stop an unreachable refresh from starting a login.
  - `is_authenticated()` is gone.
- **The EOD Drive step** asks `Skip Drive upload? [Y/n]` and declines with one generic line.
- **Rulings and incidents:**
  - Before step 1, one discrepancy was settled in the spec.
  - At step 4, one departure stopped the step before its commit, and Ray ruled on it.
  - Also at step 4, one test run reached the network and was fixed within the step.
  - All three are in §4.

## 2. What shipped, by step

| Step | Delivered | Files changed | Tests |
| --- | --- | --- | --- |
| 1 (`673064d`) | DR1: every `get_credentials` failure is a `GDriveAuthError`; `GDriveNotConfiguredError` and `GDriveUnreachableError` added | `workmain/integrations/gdrive/auth.py`, `tests/test_gdrive.py` | +6 |
| 2 (`6c6eee7`) | DR13: real annotations to built-in generics; `FakeGDriveRepository`, `FakeNotesRepository.get_by_date` and their contract tests | `workmain/database/repositories/notes_repo.py`, `workmain/database/repositories/gdrive_repository.py`, `tests/mocks/fake_unit_of_work.py`, `tests/test_fake_unit_of_work.py` | +20 |
| 3 (`74d4d6d`) | DR2–DR9, DR15: `gdrive_service`, its result types and service tests; DR3's map line | `workmain/services/gdrive_service.py`, `tests/test_gdrive_service.py`, `docs/ARCHITECTURE.md` | +57 |
| 4 (`bacd389`) | DR10, DR11, DR14: the six commands converted; `is_authenticated` deleted; `_LOGIN_PROMPT` and help texts; command tests; replacement table drafted | `workmain/cli/commands/gdocs.py`, `workmain/integrations/gdrive/auth.py`, `workmain/integrations/gdrive/__init__.py`, `tests/test_gdrive.py`, `docs/dev/results/GDOCS_COMMANDS_RESULTS.md` | +22, −16 (one of them the xpassing #207 `xfail`): passed +7, xpassed −1 |
| 5 (`75ccc12`) | DR12, DR16: the EOD question and decline line; `TestGDocsCallSite` | `workmain/workflows/eod_workflow.py`, `tests/test_eod_workflow.py` | +6 |
| 6 | This artifact | `docs/dev/results/GDOCS_COMMANDS_RESULTS.md` | — |

## 3. Acceptance criteria

| AC | Status | Evidence |
| --- | --- | --- |
| AC1.1 | Met | Ray, 20261201: § Commands and the service functions they call. The `git grep -n -e 'get_session(' … -e get_db -- workmain/cli/commands/gdocs.py` search returns nothing (exit 1), and `python3 automation/session_param_check.py workmain/services/gdrive_service.py` exits 0. |
| AC1.2 | Met | `grep -n 'workmain/services/gdrive_service.py' docs/ARCHITECTURE.md` returns one line (66); `python3 automation/architecture_check.py` prints `New findings: 0`. |
| AC1.3 | Met | `git grep -n -w is_authenticated -- workmain/integrations/gdrive workmain/cli/commands/gdocs.py workmain/services tests/test_gdrive.py tests/test_gdrive_service.py` and the `gdrive_auth.` / `gdrive.auth.` / `gdocs.is_authenticated` search both return nothing (exit 1). |
| AC1.4 | Met | `pytest tests/test_gdrive.py::TestGDriveAuth tests/test_gdrive_service.py` with the two `TestWiring` tests: 73 passed. DR1's five cases: `TestGDriveAuth::test_get_credentials_with_an_unloadable_token_raises_gdrive_auth_error_naming_gdocs_auth`, `…_with_a_refresh_google_refuses_…`, `…_with_a_refresh_that_cannot_reach_google_raises_unreachable`, `…_with_a_retryable_refresh_error_raises_unreachable`, `…_without_client_secrets_raises_gdrive_not_configured_error`; `TestOpenArchive::test_any_other_auth_failure_raises_integration_error` and `::test_missing_client_secrets_raise_service_validation_error`. |
| AC2.1 | Met | `git grep -nE -e '\brich\b' -e 'click\.echo' -e 'console\.' -e '\bprint\(' -- workmain/cli/commands/gdocs.py` returns nothing (exit 1). |
| AC3.1 | Met | Ray, 20261201: § Service functions and their tests. `pytest tests/test_gdrive_service.py tests/test_fake_unit_of_work.py`: 246 passed. |
| AC4.1 | Met | Ray, 20261201: § Command paths and their tests. `pytest tests/test_gdrive.py` with `HOME` an empty directory: 41 passed, and the directory is still empty afterwards. |
| AC5.1 | Met | Ray, 20261201: § Earlier tests and their replacements. `git grep -n -w -e 'xfail(reason="#207")' -e _format_notes_markdown -e _record_upload -e TestGDocsAuthCommand -e TestGDocsCLI -- tests` returns nothing (exit 1). |
| AC6.1 | Met | A bare `pytest`: 1991 passed, 0 failed, 0 skipped (1 xfailed, 2 xpassed). |
| AC7.1 | Met | Ray, 20261201: § EOD call site. `pytest tests/test_eod_workflow.py::TestGDocsCallSite tests/test_eod_workflow.py::TestRecordFailureReachesTheOperator`: 11 passed. |

## 4. Deviations and decisions

| # | Departure or ambiguity | Step stopped at | Resolution | Resolved by |
| --- | --- | --- | --- | --- |
| 1 | Session-open discrepancy: DR11 said `gdocs auth`'s help "keeps its first three sentences, and its fourth becomes" the new wording. Counting the summary line, the fourth sentence was the five-minute wait, not the `Reuses…` line. | 1 (before it began) | Spanner fixed DR11 to name the one line it replaces; the spec was re-approved, and step 1 began against it. | Ray, 20261201 |
| 2 | AC5.1's and AC1.3's first searches matched inside test names. One hit, `TestGDriveRepository::test_01_record_upload`, is out of scope, so neither check could return nothing. | 4 | Option (a): both searches take `-w`. The new auth-command class is named `TestGDocsAuthCommandPaths`. | Ray, 20261201 |
| 3 | On the first run of the new login tests, three tests refreshed an invented token against Google's real token endpoint, refused with `invalid_client`. A fake login token without an expiry loads back from `token.json` as expired, so `get_service()` refreshed it. | 4 | Fixed within step 4: the fake login's `Credentials` carry a future expiry. `tests/test_gdrive.py`, `tests/test_gdrive_service.py` and `TestGDocsCallSite` then pass, 104 tests, with every non-loopback connection and DNS lookup refused. Recorded in the spec's Decision Log; no spec change. | Ray, 20261201 |

**Decisions below the contract.**

| # | Step | Decision | Considered instead | Why |
| --- | --- | --- | --- | --- |
| 1 | 1 | `GDriveUnreachableError`'s one message comes from a private `_unreachable_message` | Two literal strings | DR1 gives both cases one message; one helper keeps them from drifting apart. |
| 2 | 1 | The unloadable-token test is parametrized over an unparseable file and a file missing required keys | One form only | They are the two `ValueError` forms §2 records. |
| 3 | 1 | The `RefreshError`s in tests are built as google-auth's `_handle_error_response` builds them: (message, response dict, `retryable=`) | A bare `RefreshError("…")` | The test then exercises the same `retryable` the library sets. |
| 4 | 2 | `get_recent_uploads`' contract test seeds distinct `created_at` values directly (a `GDriveUpload` added on `db_session` for real) | Calling `record_upload` | DR13: no test asserts a `created_at` value, only the order of distinct ones. |
| 5 | 2 | The fake builds sessionless `GDriveUpload` objects from the row | Returning dicts | Matches the other fakes and the real return type. |
| 6 | 3 | `gdrive_service` reaches `auth.py` through the module (`gdrive_auth.<name>`); `GDriveClient` is imported by name | Importing the auth functions by name | `TOKEN_PATH` is read at call time, and a test that patches or monkeypatches `auth.py` reaches the service; DR14 patches `gdrive_service.GDriveClient`. |
| 7 | 3 | `clockify_service.CLOCKIFY_DIR` is read at call time through the module | Copying it at import | A test can point it under `tmp_path`. |
| 8 | 3 | Drive client errors read `Drive API error: <error>` | Today's "check your connection and retry" tail | The tail guesses the cause; the error's own text names it. |
| 9 | 3 | A missing staging file's `ServiceValidationError` is one line: the message, then the hint | Two lines, as today's console print | The EOD's unattended `failure_message` then carries both. |
| 10 | 3 | Report and Clockify dry runs return before entering the unit of work | Entering it to check for a duplicate | Today's dry run reads no database for them. |
| 11 | 3 | A private `result()` closure builds `DriveUpload` with every field named; `DriveUpload`'s fields carry no defaults | Field defaults | DR6 lists the fields without defaults. |
| 12 | 3 | Each summary row's filename is computed from the artifact and date | Taking it from the attempt's result | A failed or unreached row has no result. |
| 13 | 4 | A private `_upload_options` decorator adds `--date`, `--dry-run` and `--force` to the four upload commands, in today's order and help text; `_upload_one` runs one upload | Repeating the options on each command | One statement of the shared options. |
| 14 | 4 | `--date` defaults to the string `"today"`, converted by `DateParamType` | `date.today` | Converted when the command runs, and shown in `--help` as other defaults are. |
| 15 | 4 | The command tests share a `drive` fixture (auth paths, cache and staging under `tmp_path`, `GDRIVE_TIMECARDS_ROOT`, the `GDriveClient` autospec) and `signed_in` (a valid token through `_seed_token(expiry=…)`); the renderer's `report` and `warning` calls are read in order from `mock_calls` | Setup repeated per test | DR14's setup is the same for every path. |
| 16 | 4 | The notes record failure is injected by patching `GDriveRepository.record_upload` to raise for `upload_type` `'notes'` only and call the real method otherwise | Failing every record | DR14 asks for the report and Clockify rows to be written. |
| 17 | 5 | Each exit code's stderr in `TestGDocsCallSite` is the converted command's form, and the decline test checks that only the child's echoed line names `gdocs auth` | A placeholder stderr | It shows the decline line no longer branches on the cause. |
| 18 | 3 | `_destination(root_name, artifact, on_date)` builds `<root_name>/<YYYYMM>/<subfolder>/` | Formatting the string inline at each use, as each of today's commands did | Four places need it: `DriveArchive.upload`'s `folder`, `upload`'s `destination`, and every `summarise` row, failed and unreached ones included. One function keeps them from drifting apart. |
| 19 | 3 | `_filename(artifact, on_date)` returns the artifact's file name for the day | Building the name inside `upload` only | `summarise` needs the name for an artifact with no result (failed or not reached), so it can't be read from one; the same function serves `upload`. |
| 20 | 3 | `_staging_path(artifact, on_date)` returns the staging folder plus `_filename` | A module-level dict from artifact to folder | The dict would capture `NOTES_DIR`, `REPORTS_DIR` and `clockify_service.CLOCKIFY_DIR` at import. Reading them when called lets a test point them under `tmp_path` (decision 7). |
| 21 | 3 | `_require_root()` reads `GDRIVE_TIMECARDS_ROOT` and raises `ServiceValidationError` when it is unset or blank | The check written out in both `open_archive` and `authenticate` | DR8 and DR9 require the same check with the same message, so one function is the one statement of it. `load_auth` reads the variable without it, because it reports an unset root as `None` rather than raising. |
| 22 | 3 | `_SUBFOLDERS` maps each artifact to its Drive subfolder (`Raw_Notes`, `Reports`, `Clockify`) | An `if`/`elif` per artifact; reading `SUBFOLDERS` in `workmain/integrations/gdrive/client.py` | `DriveArchive.upload` and `_destination` both need it. `client.py`'s `SUBFOLDERS` lists the folder names but doesn't map an artifact to one, and `upload_type` values differ from folder names. |
| 23 | 3 | `_MIME_TYPES` maps each artifact to the MIME type its upload uses | Passing the MIME type from `upload` to `DriveArchive.upload` | DR5 fixes `DriveArchive.upload(artifact, on_date, local_path)` with no MIME-type parameter, so the archive looks it up from the artifact. |
| 24 | 3 | `_MISSING_FILE` maps report and Clockify to today's missing-file message and its hint | Two literal branches in `upload` | One table serves both the dry run's hint and the missing-file `ServiceValidationError` (decision 9), so the two can't drift apart. Notes has no staging file to miss, so it has no entry. |
| 25 | 4 | `_FOLDER_COLUMNS` holds the three folder columns (`period` "Period", `name` "Folder", `folder_id` "Folder id") that `AUTH` and `STATUS` share | Writing the columns out in each view | DR10 gives `STATUS`'s folder section "columns as in `AUTH`", so one tuple states them once. A private name, because DR10 makes only the four views module constants a reader of the command uses. |
| 26 | 3 | `_ALREADY_UPLOADED_HINT` holds the `already uploaded` hint, `Already uploaded for this date; --force uploads another copy.` | The literal in each branch | `upload` returns it from two branches, notes and the staged files. DR6 changes the hint's promise (design study F8), so one statement of it keeps both branches saying the same thing. |
| 27 | 3 | `_LOGIN_STEP` holds `Run: workmain gdocs auth`, the next step `load_auth` sets when a login fixes the failure | The literal inline in `load_auth`, its one use | DR9 states the value for `DriveAuthState.next_step`. A named constant sits with the module's other operator-facing texts, so all of them can be read in one place. |
| 28 | 3 | `_ROOT_NOT_SET` holds DR8's message, `GDRIVE_TIMECARDS_ROOT is not set. Add it to your .env file.` | The literal inline in `_require_root`, its one use | The same reason as row 27: DR8 states the text, and it sits with the other message texts. `_require_root` (row 21) is its one use, and both `open_archive` and `authenticate` reach it through that. |

## 5. Verification

- **Test suite:** 1991 passed, 0 failed, 0 skipped, with 1 xfailed and 2 xpassed (baseline at `9d705b9`: 1895 passed, 0 failed, 0 skipped, with 1 xfailed and 3 xpassed). The #207 `xfail`, `TestGDocsCLI::test_10_upload_all_dry_run`, was one of the three xpassed; it is deleted. No `xfail` names #207. Per file:
  - `tests/test_gdrive.py`: 41 collected
  - `tests/test_gdrive_service.py`: 57 collected
  - `tests/test_fake_unit_of_work.py`: 189 collected
  - `tests/test_eod_workflow.py`: 101 collected
- **Defect shown before the fix** (step 1, #61): the six new `TestGDriveAuth` test nodes, run against `auth.py` at the commit before step 1, gave 6 failed. Against step 1's `auth.py`: 6 passed.
- **No network:** `tests/test_gdrive.py`, `tests/test_gdrive_service.py` and `tests/test_eod_workflow.py::TestGDocsCallSite` pass, 104 tests, under a throwaway pytest plugin that refuses every non-loopback connection and DNS lookup (§4 row 3).
- **Pull request checks:** PR #323 into `dev`, at the branch tip `71a1fcb`: Application suite, Commit messages, Session rules and Style check on changed lines, all pass.
- **Live verification** (close-out, 20261201, on the branch, against the live database and the operator's own Drive token; values not recorded, `CLAUDE.md` § Client Reference):
  - `workmain gdocs status`: exit 0, nothing on stderr. `Authenticated: True` with no reason and no next step, then the root folder, the cached folders and the five recent uploads. Before #207 an expired but refreshable token showed `Not authenticated` (design study F7).
  - `workmain gdocs upload all --dry-run`: exit 0, nothing on stderr. Each of the three attempts rendered with outcome `dry run`, then the summary, every report led by `[DRY RUN]`. No Drive call or record is made on a dry run (DR6).

### Commands and the service functions they call

For AC1.1. Each command's body in `workmain/cli/commands/gdocs.py`.

| Command | Builds | Calls, in order | Renders |
| --- | --- | --- | --- |
| `gdocs auth [--reauth]` | no unit of work | `gdrive_service.authenticate(reauth)` | `renderer.report(AUTH, result)` |
| `gdocs status` | one `UnitOfWork()` | `gdrive_service.load_auth()`, then `gdrive_service.get_status(UnitOfWork(), auth)` | `renderer.report(STATUS, result)` |
| `gdocs upload notes` / `report` / `clockify` | one `UnitOfWork()` | `gdrive_service.open_archive()`, then `gdrive_service.upload(UnitOfWork(), archive, <artifact>, date, force, dry_run)` | `renderer.report(UPLOAD, result, dry_run=dry_run)` |
| `gdocs upload all` | one `UnitOfWork()` per artifact | `gdrive_service.open_archive()`; for each of `ARTIFACTS`, `gdrive_service.upload(UnitOfWork(), …)`; then `gdrive_service.summarise(date, archive.root_name, attempts)` | each attempt: `renderer.report(UPLOAD, result, dry_run=)`, or `renderer.warning(str(error), stderr=True)`; then `renderer.report(UPLOAD_ALL, summary, dry_run=)`; raises `summary.error` when set |

### Service functions and their tests

For AC3.1. All in `tests/test_gdrive_service.py`.

| Function or method | Tests |
| --- | --- |
| `DriveArchive.upload` (test database, `record_scope()` spy) | `TestDriveArchive::test_upload_puts_the_file_in_the_months_subfolder_and_records_it_in_a_record_scope` (notes, report, clockify), `::test_a_record_that_fails_is_returned_as_the_warning_and_raises_nothing`, `::test_a_drive_client_error_is_raised_as_integration_error_and_records_nothing` (ensure_period_structure, upload_file) |
| `upload` (notes; `fake_uow`, `DriveArchive` autospec) | `TestUploadNotes`: `test_writes_the_markdown_and_uploads_it_through_the_archive`, `test_already_uploaded_without_force_returns_already_uploaded_and_uploads_nothing`, `test_force_uploads_over_an_existing_record`, `test_dry_run_counts_the_days_notes_and_writes_and_uploads_nothing`, `test_dry_run_of_an_uploaded_day_without_force_returns_already_uploaded`, `test_a_record_failure_is_returned_among_the_warnings`, `test_an_archive_integration_error_propagates`, and the four markdown tests in § Earlier tests and their replacements |
| `upload` (report, Clockify) | `TestUploadStagedFile`, each over report and clockify: `test_uploads_the_staged_file_through_the_archive`, `test_already_uploaded_without_force_returns_already_uploaded`, `test_force_uploads_over_an_existing_record`, `test_a_missing_staged_file_raises_naming_the_command_that_makes_it`, `test_dry_run_of_a_staged_file_reports_it_found`, `test_dry_run_of_a_missing_file_reports_it_with_the_command_that_makes_it` |
| `summarise` | `TestSummarise`: `test_all_three_uploaded_has_no_error`, `test_a_failed_attempt_and_the_unreached_rows_still_carry_their_destination`, `test_an_integration_failure_among_the_failures_makes_the_error_an_integration_error`, `test_already_uploaded_and_dry_run_rows_are_counted_apart` |
| `get_status` | `TestGetStatus`: `test_authenticated_shows_the_token_root_cached_folders_and_recent_uploads`, `test_not_authenticated_shows_the_reason_and_next_step_and_reads_nothing` (with and without a next step) |
| `open_archive` | `TestOpenArchive`: `test_without_gdrive_timecards_root_raises_service_validation_error` (unset, empty, blank), `test_builds_the_archive_over_a_client_of_the_authenticated_service`, `test_missing_client_secrets_raise_service_validation_error`, `test_any_other_auth_failure_raises_integration_error` (auth_error, unreachable) |
| `authenticate` | `TestAuthenticate`: `test_without_gdrive_timecards_root_raises_before_any_auth_call`, `test_a_usable_token_returns_already_authenticated_without_logging_in`, `test_a_failure_a_login_fixes_logs_in_and_verifies_the_months_folders`, `test_reauth_logs_in_without_reading_the_saved_token`, `test_a_failure_a_login_cannot_fix_raises_without_logging_in` (not_configured, unreachable), `test_a_failed_login_raises_without_building_the_client` (not_configured, login_failed), `test_a_drive_error_verifying_the_folders_raises_integration_error` |
| `load_auth` | `TestLoadAuth`: `test_credentials_returned_is_authenticated`, `test_without_gdrive_timecards_root_the_root_name_is_none`, `test_an_auth_failure_is_not_authenticated_with_its_reason_and_raises_nothing` (login_fixes_it, not_configured, unreachable) |

The fakes the use-case tests run on are pinned to the real repositories by `tests/test_fake_unit_of_work.py::TestGDriveContract` and the four `get_by_date` tests in `TestNotesContract`, each over real and fake.

### Command paths and their tests

For AC4.1. All in `tests/test_gdrive.py`, run as `CliRunner(mix_stderr=False).invoke(gdocs, args, obj=recording_renderer)` against the test database. Drive is replaced at `gdrive_service.GDriveClient`, the login at `InstalledAppFlow`, and Google's refusal at `Credentials.refresh`.

| Command | Path | Test |
| --- | --- | --- |
| `upload notes` / `report` / `clockify` | No flag, no record: uploaded, recorded, rendered | `TestGDocsUploadCommand::test_with_no_flag_and_no_record_uploads_records_and_renders` (each artifact; notes seeds a tagged note and reads the markdown) |
| `upload notes` / `report` / `clockify` | `--force` over a record: a second row | `TestGDocsUploadCommand::test_with_force_over_a_record_uploads_and_records_a_second_row` |
| `upload notes` / `report` / `clockify` | `--dry-run`: no client method, no row | `TestGDocsUploadCommand::test_with_dry_run_renders_a_dry_run_and_calls_and_writes_nothing` |
| `upload all` | All three uploaded | `TestGDocsUploadAllCommand::test_all_three_uploaded_renders_each_then_the_summary_and_exits_0` |
| `upload all` | Notes record fails | `TestGDocsUploadAllCommand::test_a_failed_notes_record_reaches_the_renderer_with_that_attempt_and_exits_0` |
| `upload all` | Report missing, answered `y` | `TestGDocsUploadAllCommand::test_a_missing_report_answered_y_uploads_clockify_and_exits_1` |
| `upload all` | Report missing, answered `n` | `TestGDocsUploadAllCommand::test_a_missing_report_answered_n_leaves_clockify_not_reached_and_exits_1` |
| `upload all` | `--dry-run` | `TestGDocsUploadAllCommand::test_with_dry_run_renders_dry_runs_and_calls_no_client_method` |
| `status` | Authenticated, a seeded upload among the recent rows | `TestGDocsStatusCommand::test_authenticated_shows_the_token_root_and_recent_uploads` |
| `auth` | No `--reauth`, refresh cannot reach Google: exit 3, no login | `TestGDocsAuthCommandPaths::test_a_refresh_that_cannot_reach_google_exits_3_without_logging_in` |
| `auth` | Valid token, no `--reauth`: already authenticated | `TestGDocsAuthCommandPaths::test_a_valid_token_without_reauth_is_already_authenticated_and_does_not_log_in` |
| `auth` | `--reauth`, valid token: login, then folders | `TestGDocsAuthCommandPaths::test_reauth_with_a_valid_token_logs_in_then_verifies_the_folders` |
| `auth` | No `--reauth`, revoked refresh token: reaches `login()` | `TestGDocsAuthCommandPaths::test_a_revoked_refresh_token_without_reauth_reaches_login` |
| `auth` | No `--reauth`, unloadable `token.json`: reaches `login()` | `TestGDocsAuthCommandPaths::test_an_unloadable_token_without_reauth_reaches_login` |
| `auth` | No token: login | `TestGDocsAuthCommandPaths::test_no_token_logs_in` |

### Earlier tests and their replacements

For AC5.1: each test of the gdocs commands or their helpers before this work, and the test that replaces it (spec DR14). Error exits are tested at the service, and their wiring by `tests/test_output.py::TestWiring` (`docs/standards/6-testing.md` §6.2).

| Earlier test | Replaced by |
| --- | --- |
| `tests/test_gdrive.py::TestNotesMarkdown::test_07_notes_markdown_format` | `tests/test_gdrive_service.py::TestUploadNotes::test_markdown_shows_each_notes_tag_time_and_content_under_the_days_heading` |
| `tests/test_gdrive.py::TestNotesMarkdown::test_08_notes_markdown_empty` | `tests/test_gdrive_service.py::TestUploadNotes::test_markdown_of_a_day_without_notes_has_the_heading_and_footer_only` |
| `tests/test_gdrive.py::TestNotesMarkdown::test_09_notes_markdown_multi_tag` | `tests/test_gdrive_service.py::TestUploadNotes::test_markdown_shows_several_tags_as_space_separated_brackets` |
| `tests/test_gdrive.py::TestNotesMarkdown::test_09b_notes_markdown_no_tags_defaults_internal` | `tests/test_gdrive_service.py::TestUploadNotes::test_markdown_shows_a_note_without_tags_as_internal_only` |
| `tests/test_gdrive.py::TestGDocsCLI::test_10_upload_all_dry_run` (`xfail`, #207) | `tests/test_gdrive.py::TestGDocsUploadAllCommand::test_with_dry_run_renders_dry_runs_and_calls_no_client_method` |
| `tests/test_gdrive.py::TestDriveUploadRecord::test_t18_record_is_written_in_a_record_scope` | `tests/test_gdrive_service.py::TestDriveArchive::test_upload_puts_the_file_in_the_months_subfolder_and_records_it_in_a_record_scope` (notes, report, clockify) |
| `tests/test_gdrive.py::TestDriveUploadRecord::test_t23_failed_record_is_reported_and_does_not_change_the_exit` | `tests/test_gdrive_service.py::TestDriveArchive::test_a_record_that_fails_is_returned_as_the_warning_and_raises_nothing` |
| `tests/test_gdrive.py::TestDriveUploadRecord::test_t28_upload_all_exits_zero_and_names_the_file_id` | `tests/test_gdrive.py::TestGDocsUploadAllCommand::test_a_failed_notes_record_reaches_the_renderer_with_that_attempt_and_exits_0` |
| `tests/test_gdrive.py::TestGDocsAuthCommand::test_upload_without_a_token_exits_1_at_the_auth_check_and_never_logs_in` (notes, report, clockify, all) | `tests/test_gdrive_service.py::TestOpenArchive::test_any_other_auth_failure_raises_integration_error` (auth_error, unreachable), which every upload command calls first; exit 3 by `tests/test_output.py::TestWiring::test_integration_error_exits_3_with_one_error_line` |
| `tests/test_gdrive.py::TestGDocsAuthCommand::test_auth_with_a_valid_token_returns_early_without_logging_in` | `tests/test_gdrive.py::TestGDocsAuthCommandPaths::test_a_valid_token_without_reauth_is_already_authenticated_and_does_not_log_in` |
| `tests/test_gdrive.py::TestGDocsAuthCommand::test_auth_logs_in_then_builds_the_service[reauth_with_a_valid_token]` | `tests/test_gdrive.py::TestGDocsAuthCommandPaths::test_reauth_with_a_valid_token_logs_in_then_verifies_the_folders` |
| `tests/test_gdrive.py::TestGDocsAuthCommand::test_auth_logs_in_then_builds_the_service[no_valid_token]` | `tests/test_gdrive.py::TestGDocsAuthCommandPaths::test_no_token_logs_in` |
| `tests/test_gdrive.py::TestGDocsAuthCommand::test_auth_reauth_with_a_failed_login_exits_1_without_building_the_service` | `tests/test_gdrive_service.py::TestAuthenticate::test_a_failed_login_raises_without_building_the_client` (login_failed, not_configured); a failed login now exits 3, an integration failure, by `tests/test_output.py::TestWiring::test_integration_error_exits_3_with_one_error_line` |

### EOD call site

For AC7.1. `_run_gdocs_step` runs `gdocs upload all --date YYYYMMDD` (with `--force` when backdated) through `run_workmain`: interactive with the child's output not captured, unattended with it captured.

| `gdocs upload all` exit | Before (`9d705b9`) | After | Branch of `_run_gdocs_step` | Test |
| --- | --- | --- | --- | --- |
| 0 | Every upload outcome, failed uploads included; stderr only the §4.3 record line | All uploaded, already uploaded or dry run, a failed record included: reports on stdout, a record failure as a warning on stderr | `✓ All files uploaded`, `COMPLETED` carrying any stderr as its message | `TestRecordFailureReachesTheOperator::test_t29_gdocs_step_echoes_the_line_and_completes`, `::test_t30_to_t32_slack_path_carries_the_line_in_the_message[gdocs]` |
| 1 | Missing `GDRIVE_TIMECARDS_ROOT` or a Drive auth failure, each on stdout | `ServiceValidationError`: missing `GDRIVE_TIMECARDS_ROOT`, missing `credentials.json`, or a failed upload (`Error: <n> of 3 Drive uploads failed` on stderr, each attempt's error above it as a warning on stderr) | Interactive: `Skip Drive upload? [Y/n]`; yes `COMPLETED`, no prints `Fix the error above, then retry eod` and `FAILED`. Unattended: `FAILED`, stderr in the error | `TestGDocsCallSite::test_interactive_answered_yes_skips_the_upload_and_completes[1]`, `::test_interactive_declined_fails_with_the_one_generic_line[1]`, `::test_unattended_fails_with_the_childs_stderr_in_the_error[1]` |
| 3 | Not produced | `IntegrationError`: a Drive auth failure, an unreachable refresh, or a Drive API error (`Error: <message>` on stderr; for a failed upload, `<n> of 3 Drive uploads failed`) | Same as exit 1 | `TestGDocsCallSite::…[3]`, the same three tests |
| 2 | A bad `--date` | A bad `--date` (Click usage error) | Same as exit 1; the EOD passes a date it formats itself | — |

## 6. Follow-ups

| Item | Description | Why deferred |
| --- | --- | --- |
| #207 issue body | AC1.1 and AC4.1 restate the issue's first and fourth criteria (spec Decision Log). The body needs those edits. | Made at close-out (`docs/standards/1-workflow.md` §1.2). |
| #61 | Folded into DR1 (spec Decision Log, Q3). | Closes with #207. |
| #321 | `staging/reports` is still built in four places; step 3 moved the `gdocs.py` copy to `gdrive_service.REPORTS_DIR`. | Sequenced after #207 on the board. |
| #322, #262 | Follow this spec's outside-call form (DR4, DR5). | Their own issues. |
| #318 | `--force` adds a second Drive copy instead of replacing; the hint now says so (DR6). | Parked. |
| #320 | §5.6 Confirm wording for an upload to the operator's own archive. | Its own issue. |
