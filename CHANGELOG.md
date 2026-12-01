# Changelog

All notable changes to WorkmAIn will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and project versioning follows `docs/standards/2-git.md` §2.5.

## [Unreleased]

## [1.65.0] - 2026-12-01

The `gdocs` commands queried, decided and printed in one function, so their tests could only read printed text, and an upload called Drive inside an open database scope. They now go through a service and the output module, like the other converted groups. `gdocs upload all` reported a failed upload to the EOD as success; it now exits non-zero when any upload fails (#207, with #61 folded in).

### Changed

- `workmain/services/gdrive_service.py` (new): what is uploaded to Google Drive for a day, its duplicate check, the uploads and their records. `DriveArchive` is the outside-call dependency the command passes to the upload use case; it uploads and records the upload in a `UnitOfWork(record=True)` of its own, the form #262 and #322 follow.
- `workmain/cli/commands/gdocs.py`: each command parses, builds a unit of work, calls the service and renders through the `Renderer`. `upload all` renders each attempt as it completes, asks whether to continue after a failed upload, then renders the summary and exits 1 or 3 when any upload failed. The duplicate hint says `--force` uploads another copy.
- `gdocs auth` and `gdocs status` count a token as authenticated when it loads or refreshes, so `status` no longer reports an expired but refreshable token as not authenticated, and `gdocs auth` no longer asks for a sign-in an hour after the last refresh.
- `workmain/workflows/eod_workflow.py`: the Drive step asks `Skip Drive upload? [Y/n]` and, on a decline, prints one generic line for every non-zero exit.

### Fixed

- `workmain/integrations/gdrive/auth.py`: a refused refresh, a token that cannot be loaded, and a refresh that cannot reach Google no longer escape as raw errors (#61). A Drive auth failure exits 3. A missing `credentials.json` raises `GDriveNotConfiguredError` and exits 1. A refresh that cannot reach Google, or that Google answers as unavailable, raises `GDriveUnreachableError`: exit 3, and `gdocs auth` starts no login for it. `is_authenticated()` is removed.

Suite: 1991 passed, 0 failed, 0 skipped (note: 1 xfailed, 2 xpassed) (baseline 1895 passed, 0 failed, 0 skipped).

## [1.64.1] - 2026-12-01

`workmain gdocs auth` could not obtain a Google Drive token. Its login called `InstalledAppFlow.run_console()`, which the pinned `google-auth-oauthlib` 1.2.0 does not have, and Google has blocked the copy-paste flow it used. Once a token could no longer be refreshed, Drive uploads stopped and nothing in WorkmAIn could get a new one. `gdocs auth` now logs in through the library's loopback flow, without launching a browser, and uploads never start a login (#317).

### Fixed

- `workmain/integrations/gdrive/auth.py`: `get_credentials` loads and refreshes the token but never starts a login. Where one is needed it raises `GDriveAuthError` naming `workmain gdocs auth`, so an upload with no usable token exits 1 at once instead of starting a login. The non-interactive EOD would otherwise have waited on that login, unseen, for its 1800-second timeout. The new `login()` runs `run_local_server(open_browser=False, port=0, timeout_seconds=300)`: it prints a URL to open in a browser on this computer, and waits on `localhost` for Google's redirect. A timeout or a refused sign-in raises `GDriveAuthError` and leaves the existing token as it was.
- Both token writes, after a refresh and after a login, create a new file at mode 600 and narrow an existing one to 600 before writing, instead of `chmod`-ing after the write.
- `workmain/cli/commands/gdocs.py`: `gdocs auth` calls `login()`, and its help text and pre-login message describe the loopback flow. Without `--reauth`, it asks for a sign-in whenever `is_authenticated()` is false. Until #207 redefines "authenticated", that means whenever the last refresh is more than an hour old.

Suite: 1895 passed, 0 failed, 0 skipped (note: 1 xfailed, 3 xpassed) (baseline 1880 passed, 0 failed, 0 skipped).

## [1.64.0] - 2026-11-28

The active client was stored twice, as `clients.is_active` and as the `system_state` key `active_client_id`, and nothing kept the two in step. `clients status` and `clients list` could name different clients, a key naming a deleted client made note writes fail on their foreign key, and `slack set channel` crashed. The flag is now the only store. The database holds it to one row, and every lookup goes through `ClientRepository.get_active()` (#255).

### Changed

- `workmain/database/migrations/versions/0002_active_client_flag.py` (new): moves the key into the flag and deletes it, and replaces `idx_clients_is_active` with the unique partial index `uq_clients_one_active`. It raises, changing nothing, when the key and the flag name different clients. It also rewrites the `clients` and `system_state` table comments. `Client` in `workmain/database/models.py` declares the index.
- `ClientRepository.set_active`, `clear_active` and `get_active` read and write the flag alone. `set_active` unflags before it flags.
- `notes_service.create_note`, `email_service`, the `email`, `meetings`, `reports` and `slack` commands, the EOD weekly-client guard and `scripts/compare_providers.py` look up the active client through `get_active()`. `time add` no longer reads the key it never used.
- `docs/ARCHITECTURE.md` §2 names `get_active()` as the one lookup of the active client. The §3 known-deficiency entry is removed.

Suite: 1880 passed, 0 failed, 0 skipped (note: 1 xfailed, 3 xpassed) (baseline 1862 passed, 0 failed, 0 skipped).

## [1.63.0] - 2026-11-27

86 tests were functions at module level, though `docs/standards/6-testing.md` §6.2 makes every test a method of a plain class. Every test in `tests/` is now a method of a plain `Test<Topic>` class. The move of 82 of them is the work of #290's author, merged through #312. Three Ollama tests also passed only while nothing listening on `localhost:11434` listed their model. Each now makes its own request fail (#288).

### Changed

- `tests/test_provider_foundation.py`, `tests/test_ai_foundation.py`, `tests/test_ai_providers_live.py`, `tests/test_cli_logging.py`, `tests/test_compare_providers.py`, `tests/test_cost_display.py`, `tests/test_meetings_merge.py`, `tests/test_meetings_reschedule.py`, `tests/test_notes_add.py`: every module-level test is a method of a plain class. Names, decorators and bodies are unchanged, apart from type hints and four docstrings rewritten into a one-line summary.
- `tests/test_provider_foundation.py`: `TestOllamaProvider`'s three unavailability tests patch `urllib.request.urlopen` to refuse the connection, so `OllamaProvider.check_availability` runs its failure path whatever is running on the machine. The module docstring describes the file as it is.

Suite: 1862 passed, 0 failed, 0 skipped (note: 1 xfailed, 3 xpassed) (baseline 1862 passed, 0 failed, 0 skipped).

## [1.62.0] - 2026-11-25

Every repository kept the session it was built on in a public `session` attribute, so a use case holding a repository through its unit of work could query the database around the repository's methods, and no search could tell such a read apart. Each repository now holds its session as `_session`, and CI searches for a public session attribute and for any read of another object's `_session` on every push and pull request (#283).

### Changed

- `workmain/database/repositories/`: each of the 12 repositories holds its session as `self._session`. Constructors and methods are unchanged.
- `docs/standards/4-database.md` §4.3: the repository example holds `self._session`.

### Added

- `.github/workflows/tests.yml`: two `session-rules` steps, `No public session attribute in a repository` and `No read of a repository's session outside the repositories`. Each fails on a match and on a search error.
- `tests/test_unit_of_work.py`: `TestUnitOfWork::test_repository_has_no_session_attribute`, over every class in `UnitOfWork.REPOSITORIES`. The tests that read a repository's session now take it from the scope.

Suite: 1862 passed, 0 failed, 0 skipped (note: 1 xfailed, 3 xpassed) (baseline 1850 passed, 0 failed, 0 skipped).

## [1.61.0] - 2026-11-24

Each caller decided for itself which note and time-entry writes committed together, inside its own database session, so the same write could commit as a unit from one surface and partly from another. Each grouping is now one use case that enters a unit of work its caller builds, and commits or rolls back as a whole on every surface: the CLI commands, Slack, the daemon and the Clockify pull (#278).

### Changed

- `workmain/services/notes_service.py`, `workmain/services/time_entry_service.py`: `create_note`, `apply_cf_hook_on_create`, `create_time_entry`, `create_paired_time_entry` and `link_condensed_note` are operations on an entered unit of work. The use cases `add_note`, `log_meeting_time` and `log_task_time` group them. `link_condensed_note` takes a meeting id, not a model. `create_time_entry` writes its task note through `create_note`.
- `workmain/services/clockify_service.py`: `apply_pull` takes a `UnitOfWork(record=True)` from its caller.
- `workmain/ai/note_condenser.py`: `condense_meeting` no longer writes the meeting. The condensed summary, the condensed note and the linked time entry commit together or not at all, so a failed link no longer leaves EOD treating the meeting as condensed.
- `workmain/orchestration/action_executor.py`: `ActionExecutor()` takes no session. It opens a scope for each action that needs one and sends note and time-entry actions to their use cases. `workmain/daemon/daemon.py` and `workmain/integrations/slack/slack_eod.py` no longer open a scope around it. A failed commit now reports the action's `Error: …` message, and Slack no longer posts a success message after one.
- `workmain/cli/commands/notes.py`, `meetings.py`, `time.py`, `clockify.py`: each call site closes its scope before it calls a use case.
- `workmain/database/repositories/notes_repo.py`, `time_entries_repo.py`: `NotesRepository.create` and `TimeEntriesRepository.get_by_meeting` signatures use built-in generics.
- `CLAUDE.md` § Note Write-Path Convergence is deleted. `docs/ARCHITECTURE.md` §2 and the service docstrings state the write path.

### Added

- `workmain/services/meetings_service.py`: `record_condensation`, the use case that writes a meeting's condensed summary with its condensed note and linked entry, and its line in `docs/ARCHITECTURE.md` §2.
- `workmain/database/repositories/meetings_repo.py`: `MeetingsRepository.set_condensed_summary`.
- `tests/mocks/fake_unit_of_work.py`: fakes for the repository methods the operations call, with contract tests in `tests/test_fake_unit_of_work.py`, and `tests/test_meetings_service.py`.

Suite: 1850 passed, 0 failed, 0 skipped (note: 1 xfailed, 3 xpassed) (baseline 1796 passed, 0 failed, 0 skipped).

## [1.60.0] - 2026-11-18

Claude and Gemini priced every request and every estimate at a rate written into their code whenever a rate key was missing from `config/ai_settings.json`, with no error and no warning. The rates now come only from config. `ProviderManager` refuses to load when an enabled paid provider lacks either rate key, and the error names the key. This is how it already treats a missing `max_tokens` (#155).

### Changed

- `workmain/ai/base_provider.py`: a provider declares the keys it requires from its `providers.<name>` entry in `REQUIRED_CONFIG_KEYS`, and `missing_config_keys()` returns the ones a config lacks. Construction refuses a missing declared key before the policy check and before any vendor client is built.
- `workmain/ai/providers/claude.py`, `workmain/ai/providers/gemini.py`: each declares `cost_per_1k_prompt_tokens` and `cost_per_1k_completion_tokens`, and reads them with no fallback. No rate value remains in provider code.
- `workmain/ai/provider_manager.py`: an enabled provider whose entry lacks a declared key stops the load with a `ConfigurationError` naming `providers.<name>.<key>`, before its policy is loaded. It is not recorded as a construction failure. A disabled provider is not checked.
- `docs/AI_SETTINGS_GUIDE.md`: states that a paid provider's rates are required, set by hand in its entry, and never fetched from the vendor. § How to add a new provider covers declaring required keys, and its example config carries the rate keys.
- `tests/test_provider_foundation.py`, `tests/test_ai_providers_offline.py`: the fixtures of 18 tests that built an enabled Claude or Gemini config without rate keys gain them. Their assertions are unchanged.

### Added

- `tests/test_provider_foundation.py::TestProviderConfigContract`: 14 cases covering direct construction and manager load without each rate key, disabled providers, the one comparison both paths use, and pricing at configured rates.

Suite: 1801 passed, 0 failed, 0 skipped (baseline 1787 passed, 0 failed, 0 skipped).

## [1.59.0] - 2026-11-17

`clients_service` and `tasks_service` took a session, so every test of them needed the database, and #198 could not retire the session-taking form. Both now take a unit of work. Each `clients` and `tasks` command builds one for each service call, and the services' tests run on an in-memory fake with no database. The fake repositories are checked against the real ones, and each command path runs end to end against the test database with a recording renderer (#279).

### Changed

- `workmain/services/clients_service.py`, `workmain/services/tasks_service.py`: every public function takes a `UnitOfWork`, enters it once, and returns its result from inside it. Their arguments, results and errors are unchanged.
- `workmain/cli/commands/clients.py`, `workmain/cli/commands/tasks.py`: each command builds a `UnitOfWork` for each service call and opens no `session_scope()`. `clients delete` previews and deletes with separate units of work.
- `docs/standards/5-cli.md` §5.6: the converted-command bullet and its preview sub-bullet state the unit-of-work form beside the session-taking form, and the outside-action sub-bullet applies to the session-taking form.
- `CLAUDE.md` § Note Write-Path Convergence: its three statements are scoped to `workmain/`.
- The service tests run on `fake_uow`. The `clients` and `tasks` command tests run each path end to end with nothing patched, except `click.confirm` in the `clients delete` abort test. The tasks command tests move to `tests/test_tasks_commands.py`. The `TaskStatusRepository.get_filtered` loading test moves to `tests/test_task_lifecycle.py`.

### Added

- `tests/mocks/fake_unit_of_work.py`: fakes of the 16 `ClientRepository`, `NotesRepository` and `TaskStatusRepository` methods the two services call, each with its row shapes in its docstring. Contract tests in `tests/test_fake_unit_of_work.py` run each against both the real repository and the fake, and the parity test compares signatures with `eval_str=True`.
- `tests/conftest.py`: the `recording_renderer` fixture, `create_autospec(Renderer, instance=True)`.

Suite: 1787 passed, 0 failed, 0 skipped (baseline 1707 passed, 0 failed, 0 skipped).

## [1.58.7] - 2026-11-17

The testing standard listed a test form for each case without the rule each one followed from, so two of its rules contradicted each other and each new case added another exception. §6.1 banned `get_db()` in tests, while its own record-test bullet needed it to fail a later scope. §6 is rewritten to state its rules once each. The fixtures' mechanics move into the fixtures' docstrings, which `pytest --fixtures -v` shows (#285).

### Changed

- `docs/standards/6-testing.md`: the opening, §6.1 and §6.2 are rewritten, in 660 words where they used 1,872. §6.1 states the rule the isolation follows, and drops the ban on `get_db()`, which no longer protected anything. §6.2 states where each kind of logic is tested, with one end-to-end test per path through a command. Its rules are named, not numbered, and include "A test's result depends only on what it sets up, and its changes stay inside `workmain_test` and its `tmp_path`".
- An outside-action record is tested by a spy on `record_scope()` and a read through `db_session`. Failing a later scope can't change the outcome under the fixture, so the six record tests in `tests/test_ai_costs.py`, `tests/test_clockify_service.py`, `tests/test_gdrive.py` and `tests/test_slack.py` drop it, along with `_fail_a_later_scope`, and are renamed for what they check.
- `tests/conftest.py`: the docstrings of `_test_database`, `_isolated_database` and `db_session` describe how each works.
- `tests/mocks/fake_unit_of_work.py`: the module docstring describes the fake repositories, `REPOSITORIES` and the parity tests.
- The defect-fix rule moves to `.claude/skills/session-start/references/anvil.md` § Working rules, and `docs/dev/results/_TEMPLATE_RESULTS.md` cites it there.
- The rule that a test uses inputs every open issue leaves valid moves to `docs/standards/1-workflow.md` §1.3.
- `docs/standards/4-database.md` §4.3 cites §6.2 for the record test.
- `pyproject.toml`: pytest runs with `--strict-markers -rs`. The `ruff` comment that cited §6.2 is removed.

### Added

- `tests/conftest.py`: the `fake_uow` fixture, a `FakeUnitOfWork` over an empty store.

Suite: 1707 passed, 0 failed, 0 skipped (baseline 1707 passed, 0 failed, 0 skipped).

## [1.58.6] - 2026-11-16

`workmain init`, `workmain status` and `workmain today` printed fixed text that no longer described the system: a placeholder for a setup wizard, a phase table frozen at Phase 11, and a fixed list of commands. They are removed, and running one gives Click's `No such command` error with exit 2. `init` is replaced by the setup wizard in #42 and `status` by #256; `today` is retired. `README.md`'s Quick Start named four commands that do not exist and now shows ones that do (#206).

### Removed

- `workmain/cli/interface.py`: the `init`, `status` and `today` commands, and the module `console` and imports only they used.
- `tests/test_status_command.py`, the one test of `status`.

### Changed

- `tests/test_cli_conventions.py`: `TOP_LEVEL` is `{"eod"}`, and `init` has left `EXISTING_EXCEPTIONS`.
- `README.md`: the Quick Start shows `workmain notes add`, `workmain time add` and `workmain reports preview` in place of `workmain init`, `workmain note add`, `workmain track` and `workmain report daily`.
- `docs/ARCHITECTURE.md` §2: `interface.py` holds the root `workmain` group.
- `docs/standards/5-cli.md` §5.1: the parenthetical list of top-level commands is removed; the rule stays.

Suite: 1707 passed, 0 failed, 0 skipped (baseline 1708 passed, 0 failed, 0 skipped).

## [1.58.5] - 2026-11-16

The testing standard's rule for what a test takes as an argument named three fixtures, while 123 tests took others: pytest's own fixtures, fixtures in `tests/conftest.py`, names their `parametrize` marks supply, fixtures defined in their own files, and `@patch` decorator arguments. The rule now names the places an argument may come from, and the tests that took a fixture defined in their own file, or a `@patch` argument in a plain class, now build or patch what they need in their own body (#286).

### Changed

- `docs/standards/6-testing.md` §6.2 rule 5: an argument is a fixture pytest itself provides, a fixture in `tests/conftest.py`, or a name a `parametrize` mark on the test or its class supplies; anything else, the test builds in its own body.
- `tests/test_tag_system.py`, `tests/test_templates.py`, `tests/test_time_tracking.py`, `tests/test_slack_channel_config.py`: `ts`, `loader`, `_sentinel_monday` and `_active_client` are built in the test body instead of by fixtures.
- `tests/test_cost_display.py`, `tests/test_email_service.py`: the `provider_manager` and `dirs` fixtures are replaced by context managers each test enters around its body, patching the same targets with the same values.
- `tests/test_notes_log.py`: `TestNotesLogUnitOfWork`'s t17 and t18 patch `ProviderManager.generate` in their body instead of through a decorator.

Suite: 1708 passed, 0 failed, 0 skipped (baseline 1708 passed, 0 failed, 0 skipped).

## [1.58.4] - 2026-11-14

`calendar_service` and `clients_service` each declared their own result holding only filters and totals, and each named its totals type `StatusTotals`, so two classes shared one name. Both now return one generic result, and each totals type has a name unique to its service. `calendar status`, `clients status` and `clients set active` print what they printed before (#259).

### Changed

- `workmain/services/results.py`: `Summary[T]`, a result of totals and the filters behind them, beside `Page`.
- `workmain/services/calendar_service.py`: `get_status` returns `Summary[CalendarStatusTotals]`. `StatusTotals` is renamed `CalendarStatusTotals`, and `CalendarStatus` is deleted.
- `workmain/services/clients_service.py`: `get_status` and `set_active` return `Summary[ClientStatusTotals]`. `StatusTotals` is renamed `ClientStatusTotals`, and `ClientStatus` is deleted.
- `docs/ARCHITECTURE.md`: the "Per-service status types" known deficiency is removed.

Suite: 1708 passed, 0 failed, 0 skipped (baseline 1708 passed, 0 failed, 0 skipped).

## [1.58.3] - 2026-11-14

Every service built its repositories from a session, so a test of a service needed a database. A unit of work now holds the repositories and the transaction a use case enters, with a fake in `tests/` that keeps its rows in memory, so a converted service can be tested without one. No existing service or command is converted here; #278 to #282 and the open #198 children do that (#258).

### Added

- `workmain/services/unit_of_work.py`: `UnitOfWork`, holding all twelve repositories and its transaction. It commits on a normal exit and rolls back on an exception, has no public commit, and is refused when entered twice or inside an open `session_scope()` unless it records an outside action (`UnitOfWork(record=True)`, on `record_scope()`).
- `workmain/database/connection.py`: `session_scope()` records that it is open on the calling thread, and `scope_open()` reads it.
- `tests/mocks/fake_unit_of_work.py`: `FakeUnitOfWork` and `FakeSystemStateRepository`, with tests that run each fake method against the real repository as well as the fake.
- `automation/session_param_check.py`: lists every function or method that takes a session, in the modules given or in the services a package imports.

### Changed

- `docs/standards/4-database.md` §4.1 states the unit-of-work form beside the session-taking one, and "unit of work" means only the `UnitOfWork` object in §4.1 and §4.3.
- `docs/standards/6-testing.md` §6.1 lets `tests/test_unit_of_work.py` open a `session_scope()`, and §6.2 says where the fake unit of work is and how a fake repository is written and tested.
- `docs/ARCHITECTURE.md` names `workmain/services/unit_of_work.py`'s owner, and says a surface builds a unit of work and passes it to a use case.

Suite: 1708 passed, 0 failed, 0 skipped (baseline 1635 passed, 0 failed, 0 skipped).

## [1.58.2] - 2026-11-13

Comments in 18 test files said a sentinel date, key or ID kept the test clear of production data or of other tests' rows. The test database (#257), rebuilt empty each run with every test rolled back, rules that out. Each comment now gives the value's real reason, or none. Three guards that did no work were removed or made into real checks (#273).

### Changed

- 18 files under `tests/`: isolation claims removed or replaced with the value's real reason. Docstrings that held one now pass the style check's docstring rules, without the process citations their rewritten lines held.
- `tests/test_notification_engine.py`: 2099-01-15 and 2099-01-14 are named Thursday and Wednesday. They had been named Wednesday and Tuesday.
- `tests/test_schedule_service.py`: the two fallback tests no longer delete `system_state` keys the test database never holds.
- `tests/test_report_history.py`: `test_history_empty` asserts "No reports found." instead of only the exit code.
- `tests/test_eod_workflow.py`: the four `get_filtered` stubs are unchanged. Their comments now say the stub fixes the tasks the step receives and their order. Whether the stubs are still needed is carried to #254.

Suite: 1635 passed, 0 failed, 0 skipped (baseline 1635 passed, 0 failed, 0 skipped).

## [1.58.1] - 2026-11-12

Two test files named the real client, against `CLAUDE.md` § Client Reference, and one of them also used the real Slack workspace name as test data. Both now use neutral values. One comment described collisions with production clients, which the test database (#257) rules out; it now states what the test client names actually have to avoid (#271).

### Changed

- `tests/test_client_repository.py`: the comment above the test client names states that they differ from each other and from the reserved name `internal`, and no longer names a client or mentions production data
- `tests/test_slack.py`: the report tests' Slack channel and workspace values are `#test-client-channel` and `test-workspace`

Suite: 1635 passed, 0 failed, 0 skipped (baseline 1635 passed, 0 failed, 0 skipped).

## [1.58.0] - 2026-11-12

The test suite ran on the live database: every run spent real IDs, saw live rows and could wait on a row lock the CLI held. A bare `pytest` now runs on its own database, `workmain_test`, which it empties and builds with `alembic upgrade head` before the first test, and a run whose `DB_NAME` names any other database stops before any test (#257).

### Changed

- `tests/conftest.py` sets `DB_NAME` to `workmain_test` when it is unset and refuses any other name, checks the resolved connection, and rebuilds the test database once per run in a child process
- The Slack channel tests seed their own active client instead of reading and restoring the real one
- `docs/standards/6-testing.md` §6.1 states where the test database comes from, and §6.1 and §6.2 drop the rules that existed only because tests saw live data: sentinel dates, visible committed rows and held row locks. §6.2's rules after the old rule 2 are renumbered, and every live citation of them is repointed

Suite: 1635 passed, 0 failed, 0 skipped (baseline 1630 passed, 0 failed, 0 skipped).

## [1.57.0] - 2026-11-10

Alembic now applies and records every schema change. Live had drifted from the numbered SQL migrations, which no runner applied and nothing on the database recorded; a build of them from empty failed. The first revision is a baseline taken from live's schema, and live is stamped at it (#266).

### Added

- Alembic: `alembic.ini` at the repository root; `workmain/database/migrations/env.py`, which connects through `DATABASE_URL` in `workmain/database/connection.py` and compares against the models' metadata; the revision template `script.py.mako`; and the baseline revision `versions/0001_baseline.py`, which runs `versions/0001_baseline.sql`, live's cleaned schema-only dump. A database built from empty by `alembic upgrade head` has live's schema exactly

### Changed

- `time_entries.entry_time` is NOT NULL on live and in the `TimeEntry` model, and `TimeEntriesRepository.create` requires it. No application write path sent a null; the tests that inserted entries without a time now supply one
- On live, the comments on `clients.slack_channel` and `report_recipients.client_id` no longer name the real client or cite phases
- `docs/standards/4-database.md` §4.5 states how a revision is written and applied. `docs/ARCHITECTURE.md` section 2 Data names what `workmain/database/migrations/` holds, and `docs/standards/7-file-placement.md` §7 places `alembic.ini`

### Removed

- The numbered migrations `001`–`026` and `workmain/database/migrations/__init__.py`. Git keeps them
- Migration 022's tag-vocabulary CHECK is not carried into the baseline: the tag vocabulary is configuration, read from `config/tags.json`

Suite: 1630 passed, 0 failed, 0 skipped (baseline 1630 passed, 0 failed, 0 skipped).

## [1.56.1] - 2026-11-04

Four short flags broke `docs/standards/5-cli.md` §5.5, which the standard's own reserved-flags table did not catch: it listed `-f` for `--fallback`. The flags are corrected, and a test now reads every command and option Click builds, so a name or short flag that breaks §5.3 or §5.5 fails the suite. One root cause across four application files, so this stays a hotfix (`docs/standards/2-git.md` §2.2: the file count is a proxy).

### Added

- `tests/test_cli_conventions.py`: every command name is a standard verb (read from §5.3's table), an approved verb, or a name §5.1 or §5.2 permits; names that predate the test are listed as existing exceptions, which only shrink. Each short flag means one long flag across every command, flags kept without a short form have none, and `-h` is never reassigned

### Changed

- `providers set default --fallback` no longer takes `-f`, which meant `--source` on `notes add`
- `meetings create --recurring` no longer takes `-r`, which meant `--frequency` on `meetings template add`
- `meetings upcoming --days` no longer takes `-n`, which means `--limit` everywhere else
- `time today`, `time week` and `time date` take `-C` for `--category`, as `time add` and `time edit` do; `-c` means `--content`
- The `--help` examples for `meetings create`, `meetings upcoming`, `time today` and `time week`, and the example `workmain today` prints, use the corrected flags
- `docs/standards/5-cli.md`: §5.3's approved-verb table and §5.5's reserved-flag table and no-short-form list move into `tests/test_cli_conventions.py`, which is now their one home. `--until` is no longer on the no-short-form list: `-u` is its short form on `meetings create` and `meetings template add` (Ray, 20261104)

Suite: 1630 passed, 0 failed, 0 skipped (baseline 1623 passed, 0 failed, 0 skipped).

## [1.56.0] - 2026-10-29

The `clients` commands queried, decided and printed in one function, and every error printed on stdout and exited 0. Their tests could only search printed text. They now read and write through `clients_service` and print through the CLI output module, so behaviour is tested at the service. What is read, decided and written does not change (issue #204).

### Added

- `workmain/services/clients_service.py`: `list_clients`, `get_client`, `add_client`, `preview_delete`, `delete_client`, `get_status` and `set_active`, with their result dataclasses and view formatters
- `ClientNotFoundError`, `InvalidClientNameError` and `ActiveClientDeleteError` in `workmain/services/exceptions.py`
- `ClientRepository.count_linked_records`

### Changed

- `clients delete` prints how many notes, time entries, meetings, reports, projects and report recipients will lose their client, and its question states the same counts
- `clients list` prints a titled table, `clients show` a panel, and `clients status` and `clients set active` a `Client context` report; `add` and `delete` print a `✓` line
- Every `clients` error is one `Error:` line on stderr, exit 1, with not-found suggestions on that line; refusing to delete the active client without `--force` is one of them. Ctrl-C at the `delete` prompt exits 1 with `Aborted!`
- `docs/standards/5-cli.md` §5.6 says how a converted command that takes `--force` previews and applies

Suite: 1623 passed, 0 failed, 0 skipped (baseline 1598 passed, 0 failed, 0 skipped).

## [1.55.0] - 2026-10-28

The `calendar` commands queried, classified and printed in one file, and the group's callback counted meetings on every invocation. Their tests could only search printed text. They now read and write through `calendar_service` and print through the CLI output module, so behaviour is tested at the service. What is read, classified and imported does not change (issue #203).

### Added

- `workmain/services/calendar_service.py`: `get_status`, `meetings_today`, `meetings_week`, `meetings_month`, `preview_import` and `run_import`, with their result dataclasses and view formatters
- `calendar status`, which prints the Outlook meeting count and the last import
- `InvalidICSFileError` in `workmain/services/exceptions.py`
- `MeetingsRepository.get_outlook_import_stats`, `get_outlook_between`, `get_by_outlook_id`, `get_by_outlook_ids`, `get_unlinked_by_title_on_date` and `count_all_notes`
- `ReportView.totals_when_empty`, `Renderer.report(..., dry_run=)` and `Renderer.nothing_to_do()`

### Changed

- `workmain calendar` prints its help, as every other group does; the count moved to `calendar status`
- `calendar today`, `week` and `month` print a table with `YYYY-MM-DD` dates and Day, Recurring and Status columns; cancelled meetings show as cancelled
- `calendar import` prints its preview and result as reports. A dry run's report starts `[DRY RUN]`, an import with nothing to do prints `Nothing to do.`, and a declined import prints `Cancelled.`. An invalid file is one `Error:` line, exit 1
- `ics_parser`'s fallback match and note count read through `MeetingsRepository`
- `docs/DEVELOPMENT_STANDARDS.md` §5.2 says a group's callback does no work; §5.6 describes how a converted command previews, confirms and applies, `totals_when_empty`, and the dry-run prefix

### Removed

- `calendar import --silent`/`-q`; the import always confirms

Suite: 1598 passed, 0 failed, 0 skipped (baseline 1541 passed, 0 failed, 0 skipped).

## [1.54.0] - 2026-10-26

The five `clockify` commands queried, decided and printed in one function, and the `ClockifySync` engine below them printed progress and asked its questions with raw `input()`. Their tests could only search printed text. They now read through `clockify_service` and print through the CLI output module, so behaviour is tested at the service. A Clockify failure now exits 3 with one `Error:` line on stderr, where `status` and the `sync` commands printed a line and exited 0 (issue #202).

### Added

- `workmain/services/clockify_service.py`: `get_status`, `report_range`, `save_report`, `plan_push`, `plan_entry_push`, `push`, `fetch_pull`, `classify`, `apply_pull` and `pull_result`, with their result dataclasses and `format_pending`, `format_size` and `format_hours`
- `IntegrationError` and `ClockifyNotConfiguredError` in `workmain/services/exceptions.py`. `WorkmAInGroup` reports an `IntegrationError` as `Error: <message>` on stderr, exit 3
- `ReportView.warnings_field` and `Renderer.report(..., quiet=)`: a report's warnings print on stderr whether or not it has rows, and `quiet` prints only them
- `TimeEntriesRepository.get_all`, `count_unsynced` and `get_last_synced_at`

### Changed

- `clockify status` prints a panel titled `Clockify #<workspace id> — <user>`, with the full workspace id. A rejected API key exits 3, and a missing one exits 1
- `clockify sync push`, `pull` and `both` print a report of what was pushed, imported, linked, skipped and failed when they finish, in place of per-entry progress lines. A run with failed entries exits 3 when Clockify refused them, otherwise 1, after printing its report. An entry in Clockify whose link was not recorded is still reported on stderr and does not change the exit
- `clockify sync pull` asks about each Clockify entry in turn, with `click.prompt` in place of `input()`. Each conflict is checked after the answers already given, as before. An ignored tag is reported on stderr
- `clockify sync pull --silent`'s help states that conflicts are imported as separate entries, which is what it does
- `clockify report save` prints the saved file as a panel and exits 3 on a Clockify failure, where it exited 1
- The clockify date options take `DateParamType`
- `time add`'s push uses `clockify_service`
- `docs/DEVELOPMENT_STANDARDS.md` §5.6 describes the integration exit, a result that partly fails, a command whose service calls another system, and a report's warnings

### Removed

- `workmain/integrations/clockify/sync.py` (`ClockifySync`, `SyncConflict`), and `tests/test_clockify_sync.py`, whose behaviour is now tested at the service

Suite: 1541 passed, 0 failed, 0 skipped (baseline 1472 passed, 0 failed, 0 skipped).

## [1.53.0] - 2026-10-23

The four AI cost commands (`meetings costs`, `notes costs`, `providers costs`, `reports costs`) queried, decided and printed in one function, through a renderer in `workmain/utils/cost_display.py` that ran its own queries. Their tests could only search printed text. They now read through `ai_cost_service` and print through the CLI output module's new report view, so behaviour is tested at the service. An exception no command handles is now one `Error:` line instead of a traceback, and the CLI's log level follows `LOG_LEVEL` (issue #201).

### Added

- `ai_cost_service.cost_summary`, `condensation_costs` and `report_costs`, returning a `CostReport` of totals, breakdowns and detail
- `ReportView`, `Section` and `Renderer.report` in `workmain/cli/output.py`: a title from the filters, aligned totals lines, then each section with rows as a collection
- `MonthParamType` in `workmain/cli/params.py`
- `format_count`, `format_cost`, `format_refused`, `format_provider_name` and the shared cost views in `workmain/utils/cost_display.py`

### Changed

- The four cost commands print the period as `from=…, to=…` in their title, show a refused reply in its own `Refused` column, and print a list instead of a table where a table would not fit
- A bad `--date`, `--start`, `--end`, `--month` or `--limit` on a cost command is a usage error, exit 2. A failure inside one exits 1 with `Error:` on stderr, where it printed a red line and exited 0
- `WorkmAInGroup` reports an exception no command handled as `Error: <type>: <message>` on stderr, exit 1, and logs the traceback at `DEBUG`. This reaches every command through the root group
- The CLI's log level is read from `LOG_LEVEL`, defaulting to `WARNING`; `.env.example` sets `WARNING`
- `resolve_date_window` takes parsed dates
- `workmain/services/__init__.py` exports `ai_cost_service`
- `docs/DEVELOPMENT_STANDARDS.md` §5.6 describes the report view and how an unhandled exception is reported

### Removed

- `render_cost_summary`, `render_cost_rows`, `render_cost_breakdown` and `render_condensation_costs` from `workmain/utils/cost_display.py`, which no longer imports Rich
- `format_date_window_label`

Suite: 1472 passed, 0 failed, 0 skipped (baseline 1434 passed, 0 failed, 0 skipped).

## [1.52.2] - 2026-10-23

Tests that drive refusal, fallback and cost recording built their `ProviderManager` from a copy of the live `config/ai_settings.json`, so they took the operator's provider routing as a hidden premise. Routing reports to Claude first turned the suite red, and a test whose stub was not on the routed path called the real vendor API and was billed. `stubbed_manager` now takes each test's routing as a required argument, and a provider the test does not stub raises instead of being called (issue #236).

### Changed

- `report_types` routing for `daily_internal`, `weekly_client` and `note_condensation` is Claude primary with Gemini fallback, as set through `workmain providers set default`
- `providers.claude.notes` and `providers.gemini.notes` name the model only
- `tests/mocks/stub_providers.py` `stubbed_manager` takes a required `routing` argument and makes every configured provider the test does not stub raise `UnstubbedProviderCall`
- `docs/DEVELOPMENT_STANDARDS.md` §6.2 rule 8: a test that builds a real `ProviderManager` states the routing it needs

### Removed

- `stubbed_manager`'s `edit` parameter and `drop_fallback`; `routing` states "no fallback" as `(primary, None)`

Suite: 1434 passed, 0 failed, 0 skipped (baseline 1429 passed, 0 failed, 0 skipped).

## [1.52.1] - 2026-10-16

EOD step 4b, `reports resend` and `email save` each made an email draft by running `workmain email save` as a child process, because no function made one. A failure inside the child reached the step only as an exit code, and `email save` exited 0 when it found no report, so the step reported a draft that was never made. The draft logic is now a service the three callers call directly. Step 4b reports the draft's path, or the error that stopped it (issue #104).

### Added

- `email_service.build_draft` and `email_service.save_draft`, holding the draft logic moved from `email.py`
- `NoReportFoundError`, raised when no saved report matches the template

### Changed

- EOD step 4b saves the daily draft in process. Its result carries the draft's path and says when the draft has no recipients, and a failure carries the error's message
- `reports resend` saves its draft through `email_service.save_draft`, and says when the draft has no recipients
- `email save` and `email preview` print `Error: …` and exit 1 when no saved report matches the template. The Friday EOD step 8, which still runs `email save weekly_client`, now fails on that exit when not interactive

Suite: 1429 passed, 0 failed, 0 skipped (baseline 1418 passed, 0 failed, 0 skipped).

## [1.52.0] - 2026-10-16

`notes log` and `meetings condense` each set a time entry's `note_id` themselves when repointing the meeting's entry to the condensed note, outside `TimeEntriesRepository`, with the same block copied into both commands. Both now call one service function, which repoints through the repository or creates the entry when the meeting has none. What either command writes and prints is unchanged (issue #168).

### Added

- `time_entry_service.link_condensed_note`: repoints the earliest time entry of the condensed meeting on its date to the condensed note, or creates one from the meeting

### Changed

- `TimeEntriesRepository.update()` takes an optional `note_id`
- `notes log` and `meetings condense` repoint or create the condensed meeting's time entry through `link_condensed_note`

Suite: 1418 passed, 0 failed, 0 skipped (baseline 1411 passed, 0 failed, 0 skipped).

## [1.51.0] - 2026-10-15

Repository methods returned rows whose related records were loaded lazily, so a caller that read a note, project, meeting or recipient on each row issued one query per row. Nothing was wrong with the result, so it went unnoticed, but the cost grew with the data. Every repository method whose callers read a related record on each row now loads it with the rows, and `docs/DEVELOPMENT_STANDARDS.md` §4.3 states the rule for every repository, with §6.2 stating how it is tested (issue #223).

### Changed

- `TimeEntriesRepository.get_unsynced_entries`, `get_by_date`, `get_date_range`, `get_for_date_client`, `get_by_meeting` and `find_by_description_like`, `NotesRepository.get_filtered`, `get_by_date` and `get_date_range`, and `EmailRepository.get_all_recipients` and `list_for_client` load the related records their callers read on each row
- `clockify sync push` builds each entry's Clockify payload from the entry's loaded project, instead of querying the project once per entry

### Removed

- `ClockifySync._get_clockify_project_id`

Suite: 1411 passed, 0 failed, 0 skipped (baseline 1398 passed, 0 failed, 0 skipped).

## [1.50.0] - 2026-10-15

Five places outside the repository layer set columns on a report row themselves, and the rule for confirming a report was written once per caller. The EOD review step had no guard, so pressing `[c]` on a corrected report it reopened turned it into a confirmed one and dropped it from `reports corrections`. Every report write now goes through `ReportsRepository`, and one confirm rule covers `reports confirm`, the EOD review and the Slack `confirm_report` intent (issue #167).

### Added

- `ReportsRepository.confirm`, `flag_correction` and `record_slack_post`

### Changed

- `reports confirm`, the EOD `[c]onfirm` branch and the Slack `confirm_report` intent confirm through `ReportsRepository.confirm`, which leaves a confirmed or corrected report unchanged
- The Slack `correct_report` intent flags the correction through `flag_correction`, and `slack post weekly` records the post through `record_slack_post`. A post record whose report is missing is reported on stderr as a failed record

### Fixed

- EOD `[c]` on a report already confirmed or corrected made a change: it re-stamped a confirmed report and turned a corrected one into confirmed. It now prints that the report is already reviewed and makes no change
- The EOD skip message and the Slack correction handler's docstring said a daily report's status controls the weekly report. The weekly is built from notes, and both texts are corrected

Suite: 1398 passed, 0 failed, 0 skipped (baseline 1380 passed, 0 failed, 0 skipped).

## [1.49.0] - 2026-10-15

Each `tasks` command queried, decided and printed in one function, so its tests could only search printed text whose layout depended on terminal width, and a table could cut a value or drop it: Rich read a bracketed ID such as `[#85019]` as a style and printed nothing, so `tasks today` showed no IDs. Commands now parse their arguments with Click types, call a service that returns typed values, and hand the result to one renderer that prints it by a written rule (issue #58).

### Added

- `workmain/cli/output.py`: one `Renderer`, reached through Click's context, that prints a collection as a table while its key columns fit and it is at most 30 lines, and otherwise as a labelled `Label: value` list, with nothing cut; a record as a panel; and a numbered picker that takes a number or `q`
- `workmain/cli/params.py`: `DateParamType` (`today`, `yesterday`, ISO dates) and `PickParamType`, built on `click.IntRange`
- `workmain/services/tasks_service.py` and `workmain/services/results.py`: the tasks service and the `Page` every collection query returns

### Changed

- The `tasks` commands print through the renderer. Task content is shown in full, titles and empty results name the filters applied (`No tasks found (status=active).`), `tasks show` is a panel, and the picker offers only notes tracked as tasks, in every status, and says when the list was capped
- A bad `--status` or `--date` is a Click usage error: it exits 2 with the error on stderr, where it exited 1 on stdout. Other `tasks` errors print `Error: <message>` on stderr and exit 1
- `WorkmAInGroup` moved to `workmain/cli/output.py` and turns a service validation error into Click's `Error:` line for every group, where an unconverted group would have printed a traceback. Its "Not implemented" message prints unwrapped
- `TaskStatusRepository.get_filtered` loads each task's note in the same query
- `docs/DEVELOPMENT_STANDARDS.md` §4.3, §5.6, §6.2 and §7 describe the renderer, a converted command, and how a service, the renderer, a parameter type and a command are each tested. The retired `carryover` verb leaves §5.3

### Fixed

- `tasks today` printed no task IDs, and `tasks show` printed no meeting ID and an empty Tags line, because Rich dropped bracketed text
- The `tasks` picker selected the second-to-last match when given `-1`

Suite: 1380 passed, 0 failed, 0 skipped (baseline 1327 passed, 0 failed, 0 skipped).

## [1.48.1] - 2026-10-14

Several Slack and provider failures printed an error and exited 0, so a caller reading the exit code took the failure for a success. The EOD Thursday step treats only a non-zero exit as a failure, so a weekly Slack post that was never made was recorded as completed. `providers test` also reported an enabled provider that failed to construct, such as one with no API key, as disabled (issue #225).

### Fixed

- `slack post weekly` reports a missing Slack token, or a post Slack refuses, on stderr and exits 3, and a missing channel on stderr and exits 1. `slack auth` reports a missing or rejected token on stderr and exits 3. Each exited 0 with the error on stdout
- The unattended EOD Thursday step records a failed weekly Slack post as failed, with the command's stderr in the error. On a non-zero exit the step prints the child's exit code, where it named "user aborted or already posted" as the cause
- `ProviderManager` no longer counts an enabled provider whose constructor raised as disabled. `providers test` prints the construction error on stderr and exits 3, where it printed "is disabled" and exited 0, and `providers list` shows it as `error`, not `disabled`. A provider set `enabled: false` is unchanged

Suite: 1327 passed, 0 failed, 0 skipped (baseline 1316 passed, 0 failed, 0 skipped).

## [1.48.0] - 2026-10-14

Exit code 2 meant two things: Click exits 2 for every usage error (an unknown option, a missing argument, a rejected value), and the AI commands also exited 2 for a provider integration error, so a caller could not tell a mistyped option from a provider outage. An integration error now exits 3, and 2 is left to Click. The four AI cost commands also turned a usage error into exit 0; they now let it reach Click, which prints it on stderr and exits 2 (issue #220).

### Changed

- `failure_exit_code` returns 3 for an integration error, so `meetings condense`, `reports save` and `reports preview` exit 3 where they exited 2. `providers test` exits 3 for an unavailable provider, a refused or incomplete reply, or any other failure
- `docs/DEVELOPMENT_STANDARDS.md` §5.6: `2` is a usage error, which Click exits with itself; `3` is an integration error (API, auth)

### Fixed

- `meetings costs`, `notes costs`, `providers costs` and `reports costs` with a mutually exclusive date-flag pair, or `--end` without `--start`, print Click's usage error on stderr and exit 2, where they printed it on stdout and exited 0

Suite: 1316 passed, 0 failed, 0 skipped (baseline 1310 passed, 0 failed, 0 skipped).

## [1.47.0] - 2026-10-13

Every repository method committed on its own, so a command that made two writes could not save them together: interrupting `time add` between the note and its time entry left an orphan note behind. Repositories now only flush. The code that opens a session owns the unit of work, commits once it is complete or before it waits on a prompt, an editor, a child process or an outside service, and contains a caught failure in a savepoint. A write that records something already done outside the database (an AI call billed, a file in Drive, a Slack post, an entry in Clockify) commits in its own session so a later failure can't undo it, and a failed record is reported on stderr without changing the exit status (issue #96).

### Changed

- `workmain/database/repositories/`: every `commit()` is a `flush()`. `ReportsRepository.delete`, which had no caller, is removed
- `workmain/database/connection.py`: `record_scope()`, a `session_scope()` with a 5-second `lock_timeout`, opens every outside-action record's session
- `workmain/orchestration/action_executor.py`: each action runs in a savepoint and no handler commits. The daemon and the Slack EOD manager post an action's result to Slack only after its session has committed
- `meetings merge`, `meetings reschedule`, `notes add`, `notes log` and `time add` commit their writes before each follow-up prompt, so cancelling the prompt keeps them. `notes log` saves each note line, and its condensation, in a savepoint
- `gdocs upload`, `slack post weekly` and the Clockify sync record what they did in a session of their own. A Clockify entry whose link fails to record is listed as "In Clockify but not recorded locally", not as a failed push
- The EOD Clockify, Drive and weekly-Slack steps carry a child command's stderr warning into the step's completion message on the Slack EOD path. CLI start-up captures Python warnings into the log, so stderr carries only a command's own lines
- `workmain/utils/ics_parser.py`: `migrate_series_uid_records`, a one-time migration with nothing left to migrate, is removed with its three tests
- `docs/DEVELOPMENT_STANDARDS.md` §4.1, §4.3, §6.1: the unit-of-work, commit-before-wait, savepoint and outside-action rules

### Fixed

- A failure in the second write of a Slack `create_time_entry` action, or a Ctrl-C between the note and the time entry in `time add`, no longer leaves an orphan note
- `ai_cost_service.link_report` links cost rows in the caller's session, so the link commits or rolls back with the report it points to

Suite: 1310 passed, 0 failed, 0 skipped (baseline 1278 passed, 0 failed, 0 skipped).

## [1.46.0] - 2026-10-13

Every database session application code opened was hand-written: `get_session()`, then a `try`, then `session.close()` in a `finally`. `DatabaseConnection.session_scope()`, which commits on success, rolls back on an error and always closes, existed but was never used. Every session under `workmain/` now opens through `session_scope()`, so each command and job saves its work, undoes it on an error and releases the connection in one place (issue #95).

### Changed

- `workmain/cli/`, `workmain/daemon/`, `workmain/services/ai_cost_service.py`, `workmain/integrations/slack/slack_eod.py`, `workmain/workflows/eod_workflow.py`: every `get_session()` / `try` / `finally` block is a `with db.session_scope() as session:` block with an unchanged body. A handler that catches an error and carries on wraps the block, so the scope has rolled back before it runs
- `docs/DEVELOPMENT_STANDARDS.md` §4.1: `session_scope()` is the only way application code opens a session, a handler that recovers sits outside the `with`, and `SystemExit` and `KeyboardInterrupt` skip both commit and rollback. §4.2: no database object is read after its scope

### Fixed

- Daemon T2/T3 meeting-trigger scheduling and `workmain status` read database objects after their session closed. Both now read what they need while the session is open; under `session_scope()`'s commit the old reads would have raised `DetachedInstanceError`

Suite: 1278 passed, 0 failed, 0 skipped (baseline 1274 passed, 0 failed, 0 skipped).

## [1.45.2] - 2026-10-12

Five test files that test no CLI command were built on `unittest.TestCase`, so their tests could not take a pytest fixture. They built their own database sessions, temporary directories and cleanup in `setUp` and `tearDown` instead, and a full `pytest` run left 32 temporary directories behind in the system temp directory. Those five files are now plain pytest classes, every test keeps its name and every assertion, and a full run leaves nothing behind (issue #200).

### Fixed

- `tests/test_orchestration.py`, `tests/test_eod_workflow.py`, `tests/test_action_executor.py`, `tests/test_eod_pipeline.py`, `tests/test_self_invoke.py`: plain pytest classes. Tests take `db_session`, `tmp_path` and `caplog` as arguments, and the four sessions the tests opened themselves and their hand cleanup are gone
- Temporary directories that tests left behind: `_make_store()` in `tests/test_orchestration.py` no longer falls back to `tempfile.mkdtemp()`; the seven `providers set default` tests in `tests/test_provider_foundation.py` take `tmp_path`; `tests/test_report_correction.py` removes the directory it creates

### Changed

- `docs/DEVELOPMENT_STANDARDS.md` §6.2 rules 6 and 7: a test is a method of a plain class that takes what it needs as arguments, and a test's directory is `tmp_path`

Suite: 1274 passed, 0 failed, 0 skipped (baseline 1274 passed, 0 failed, 0 skipped).

## [1.45.1] - 2026-10-12

Tests reached the live database. The `db_session` fixture isolated only its own session, so a command run through `CliRunner`, or application code a test reached, opened a session of its own. Tests written that way committed real rows and deleted them in `tearDown`. Some changed the live active client until they finished, and a run that did not complete left rows behind. Every test now runs inside one database transaction that is rolled back, and a full `pytest` run commits nothing (issue #136).

### Fixed

- `tests/conftest.py`: the autouse `_isolated_database` fixture binds the application's session factory to a transaction the test owns, with `join_transaction_mode="create_savepoint"`. Every session any code opens during a test joins it, and it is rolled back at teardown. During a test, `DatabaseConnection.close()` raises
- Deleted from the live database: three leaked `reports` rows dated 2099-01-18, and the `ai_costs` rows earlier test runs wrote

### Changed

- `db_session` is a session from the same factory application code uses, and its `commit()` is no longer redirected to `flush()`
- Tests of a database failure inject the failure themselves instead of depending on live data
- `docs/DEVELOPMENT_STANDARDS.md` §6.1 states how every test is isolated, and §6.2 agrees with it

### Removed

- The `session_for_command` and `_block_live_cost_recording` fixtures, which the transaction fixture replaces

Suite: 1274 passed, 0 failed, 0 skipped (baseline 1271 passed, 0 failed, 0 skipped).

## [1.45.0] - 2026-10-11

WorkmAIn paid for AI replies that never reached its cost record. Daemon narration, task match and note dedup wrote no `ai_costs` row; reports, condensations and intent parses wrote one only if the caller's own work then succeeded; and a reply refused as incomplete was never recorded. Every reply a provider returns is now recorded once, from `ProviderManager.generate`, and `ai_costs` is the only record of cost (issue #191).

### Added

- `workmain/services/ai_cost_service.py`: the one place `ai_costs` rows are written, each in its own session, so a caller's failure cannot lose the row. A recording failure logs a warning and never fails the AI call
- `ai_costs.refused` and `ai_costs.finish_reason` (migration `025`): a reply that was billed but rejected as cut off, stopped or empty is recorded and marked
- Cost rows for daemon narration, task match, note dedup and `workmain providers test`

### Changed

- `ProviderManager.generate` records every reply it receives, including a refused primary reply and the fallback reply after it, and returns their row ids on the reply
- `ai_costs.interaction_type` holds the call type as named in `config/ai_settings.json` (`daily_internal`, `note_condensation`, …) or `providers_test`. Migration `026` renamed existing rows and the CHECK constraint is gone
- Reports no longer carry cost in their metadata; `workmain reports costs` reads `ai_costs`. Migrations copied the models and provider totals only the reports held, then removed the cost keys
- `workmain providers costs`, `meetings costs`, `notes costs` and `reports costs`, and the token lines of `meetings condense`, `reports save` and `providers test`, show prompt, answer and thinking tokens separately, with `—` where a provider reports no thinking count
- The Claude and Gemini status check (`workmain providers list`, `providers test`) is a model lookup and no longer sends a billed generation request
- `condense_meeting` returns a fourth value, the cost row ids for that condensation

### Removed

- `CostTracker` and its exports
- `Report.ai_provider`, `.total_cost` and `.total_tokens`, and the uncalled `get_cost_summary` and `get_costs_by_date` report-cost readers

Suite: 1271 passed, 0 failed, 0 skipped (baseline 1232 passed, 0 failed, 0 skipped).

## [1.44.0] - 2026-10-11

Gemini bills its thinking tokens as output, but WorkmAIn priced and recorded only the answer, so a Gemini request's recorded cost was about half its bill. `ai_costs` also recomputed `total_tokens` from prompt and answer, which dropped thinking from every stored total. Thinking is now priced at the completion rate, recorded on every provider that reports it, and every stored total is the provider's own (issue #149).

### Added

- `GenerationResponse.thinking_tokens`: how many of a reply's output tokens were thinking, from Gemini's `thoughts_token_count` and Claude's `output_tokens_details.thinking_tokens`; `None` for Ollama, which reports none
- Migration `024`: nullable `ai_costs.thinking_tokens`. Rows written before it carry `NULL`
- `thinking_tokens` in a report row's metadata

### Changed

- `completion_tokens` is every output token the provider billed, thinking included, on every provider. Gemini's now adds its thinking count, so Gemini costs and token totals rise from this release
- `ai_costs.total_tokens` stores the provider's reported total instead of prompt plus answer
- `scripts/compare_providers.py` prints the reply's own thinking count
- `docs/AI_SETTINGS_GUIDE.md`: the completion rate prices thinking too

Suite: 1232 passed, 0 failed, 0 skipped (baseline 1221 passed, 0 failed, 0 skipped).

## [1.43.0] - 2026-10-11

A reply cut off at its token cap was used as if it were complete, on every provider and every call type: a cut-off report was saved and delivered, a cut-off summary was stored, and `workmain providers test` reported success. Every reply now states how it finished, and a cut-off, stopped or empty reply is refused. A fallback that answers in the primary's place is now reported wherever the result is shown (issue #148).

### Added

- `GenerationResponse.finish` (`FinishStatus`: `COMPLETE`, `CUT_OFF`, `STOPPED`) and `finish_reason`, mapped by each provider from its vendor's own signal
- `require_complete()` and `IncompleteResponseError`: a refusal names the call type, the cap, the provider, the vendor reason and the `max_tokens` setting to raise
- `FallbackNotice`, returned by `ProviderManager.generate()` when the fallback answers. Reports store its reason in the report row's metadata; `reports save`, `meetings condense`, `notes log` and the EOD report and condense steps show it

### Changed

- `ProviderManager.generate()` refuses an incomplete reply from either provider, keeps the cause in its no-fallback and manual-mode errors, and logs every primary failure
- `reports save`, `reports preview`, `meetings condense` and `providers test` write errors to stderr and exit non-zero: `2` for a provider failure, `1` otherwise
- `providers test` fails on a cut-off or empty reply
- EOD report step: a skip or failed retry after a failed generation, or a zero exit with no report row, returns `FAILED`; the completion message names the provider that answered and any fallback
- EOD condense step: a failed condensation fails the step after the remaining meetings are condensed; a recovered fallback appears in the step message
- Slack: a provider failure during intent parsing is reported as one, and the failure footer says that `continue` retries and `skip` skips
- `workmain` CLI processes log to stdout, so stderr carries only a command's own error or warning
- `scripts/compare_providers.py` judges a run by the response's finish status
- `docs/DEVELOPMENT_STANDARDS.md` §5.6: errors, and warnings a caller must receive, go to stderr
- `docs/AI_SETTINGS_GUIDE.md`: fallback behaviour and what happens when a reply reaches `max_tokens`

### Removed

- `ProviderManager`'s fallback notification list and its accessors, which nothing read
- `finish_reason` and `stop_reason` from provider response metadata

Suite: 1221 passed, 0 failed, 0 skipped (baseline 1164 passed, 0 failed, 0 skipped).

## [1.42.2] - 2026-10-09

Gemini 3.6 Flash produced daily, weekly and condensation output well below what `claude-sonnet-5` produces from the same data. Gemini now runs `gemini-3.1-pro-preview`, which Ray judged comparable in a side-by-side on 2026-10-08's data. Gemini had also never received a system prompt, because `GeminiProvider` pasted it into the user message (issue #181).

### Added

- `scripts/compare_providers.py`: sends one date's production prompts to a candidate and a baseline provider and writes their output side by side. It writes nothing to the database, and it exits `1` if any run fails, is truncated, returns empty content or is skipped

### Changed

- `GeminiProvider.generate()` sends the system prompt as `system_instruction` and the prompt unaltered
- `NoteCondenser.condense_meeting()` gets its notes from `select_condensation_notes()` and its request from `build_condensation_request()`, so the comparison script builds the same request
- `config/ai_settings.json` `providers.gemini.model` is `gemini-3.1-pro-preview`, at its published price
- `docs/AI_SETTINGS_GUIDE.md` § Gemini-Specific Fields no longer quotes prices; `config/ai_settings.json` holds them

### Removed

- `NoteCondenser.needs_condensation()`, which had no caller

Suite: 1164 passed, 0 failed, 0 skipped (baseline 1155 passed, 0 failed, 0 skipped).

## [1.42.1] - 2026-10-07

Every Gemini request carried `temperature: 0.3` from its payload policy. Since Gemini 3.6 Flash the value has no effect, and Google has announced that later Gemini models reject requests carrying `temperature`, `top_p` or `top_k`, so moving to a newer model would have made every Gemini request fail (issue #179).

### Changed

- `GeminiProvider` no longer requires a `sampling` key in its policy, and neither `generate()` nor `check_availability()` sends a sampling parameter. A `sampling` key left in the policy is ignored
- `docs/AI_SETTINGS_GUIDE.md` § The request payload policy describes only the Gemini parameters that are sent

### Removed

- `"sampling": {"temperature": 0.3}` from `config/providers/gemini/settings.json`

Suite: 1155 passed, 0 failed, 0 skipped (baseline 1154 passed, 0 failed, 0 skipped).

## [1.42.0] - 2026-10-06

Seventeen test functions had no assertion. They reported a result by returning it, which pytest ignores, so they passed whatever the code did. Six of them covered code that nothing in the application called. That code is deleted along with them, and the rest now assert what their names state. Seven other tests with no assertion now check that the path their names describe was taken (issue #137).

### Changed

- `tests/test_tag_system.py` and `tests/test_templates.py` are rewritten. Each test names the behaviour it asserts, and template tests cover every template that `list_templates()` returns
- Seven tests in `tests/test_client_repository.py`, `tests/test_delivery.py`, `tests/test_provider_foundation.py` and `tests/test_report_correction.py` now assert the path their names describe
- `pyproject.toml` makes `PytestReturnNotNoneWarning` an error, so a test that returns a value fails the suite
- `docs/DEVELOPMENT_STANDARDS.md` §3.7 no longer says secrets are encrypted at rest. Nothing encrypts them, and `.env` must be `chmod 600`

### Removed

- `workmain/utils/encryption.py` and `workmain/config_manager/validator.py`, which nothing imported
- `ConfigLoader.get_database_config` and `get_with_env_override`, `DatabaseConnection.test_connection` and `get_table_count`, `TagSystem.get_tags_for_report`, and `TemplateLoader.get_sections`, none of which had a caller
- `tests/test_config_system.py` and `tests/test_db_connection.py`
- The unused `Fernet` and `Path` imports in `workmain/integrations/clockify/auth.py`

## [1.41.0] - 2026-10-06

`GeminiProvider` never set `automatic_function_calling`, so `google-genai` 2.x sent every Gemini request through its automatic function calling loop, which logged a warning once per process. The application passes no tools, so output was unaffected, but every request took a path the application never chose (issue #129).

### Changed

- `config/providers/gemini/settings.json` declares `"automatic_function_calling": {"disable": true}`, and `GeminiProvider` requires the key and sends it unchanged on both `generate()` and `check_availability()`. Gemini requests take the SDK's direct path, and the warning no longer appears
- The Claude and Gemini policy `description` fields no longer list their keys. They point to `docs/AI_SETTINGS_GUIDE.md` § The request payload policy, which now also says why Gemini disables automatic function calling

## [1.40.0] - 2026-10-06

`tests/test_ai_clients.py` held two kinds of test under one name. One kind made real, billed API calls; the other was offline payload-contract tests. The live tests returned early when a key or a flag was missing, and pytest reports an early return as a pass, so a run that skipped them looked identical to one that ran them (issue #131).

### Added

- `tests/test_ai_providers_live.py`, which holds the six tests that call the Anthropic and Google APIs. Each is a pytest skip when the key it needs is absent, and each asserts on one provider
- `offline_provider_env` fixture in `tests/conftest.py`: fake keys for both vendors, with both vendor clients patched
- `docs/DEVELOPMENT_STANDARDS.md` §6: the application suite is a bare `pytest` from the repository root, and no other invocation stands in for it unless a spec says so. Recorded test evidence states passed, failed and skipped, writing each count even when it is zero

### Changed

- `tests/test_ai_clients.py` renamed to `tests/test_ai_providers_offline.py`. Provider initialization and cost-estimation checks moved there from the live tests and run under fake keys
- `tests/test_ai_foundation.py::test_provider_status` no longer needs real credentials
- The results and spec templates record the suite as `<passed> passed, <failed> failed, <skipped> skipped`

### Removed

- `SKIP_API_TESTS` and every early-return gate in the suite
- `test_token_counting`, which passed on the `len(text) // 4` fallback. Tokenizer coverage belongs to issue #124

Suite: 1124 passed, 0 failed, 0 skipped (baseline 1123 passed, 0 failed, 0 skipped). With both keys empty: 1118 passed, 0 failed, 6 skipped.

## [1.39.0] - 2026-10-05

Nine reads of the `Report` model outside the repositories built their own queries, so how reports were selected and ordered could only be tested through a command's printed output. That is the dependency that broke `test_history_desc_order` in #156 (issue #157).

### Added

- `ReportsRepository.get_latest_for_date`, `list_by_report_date` and `list_slack_posted`
- `session_for_command` in `tests/conftest.py`, which hands the `db_session` session to code that opens its own session through `get_db()`, so a command's real query runs against seeded rows that are rolled back

### Changed

- `reports confirm`, `correct`, `list`, `history`, `show` and `resend`, `slack status`, `slack post weekly` and the Slack intent actions read reports through `ReportsRepository`. What each selects is unchanged
- `slack status` breaks ties between reports on the same date by newest id; their order was undefined

### Removed

- `already_posted` from `workmain/integrations/slack/client.py`; `slack post weekly` checks through `list_slack_posted`
- Two `reports list --status` tests whose assertions matched the table title and could not fail

Suite: 1123 passed (baseline 1105 passed).

## [1.38.0] - 2026-10-03

Nothing stopped an AI call being routed to a provider that could not serve it: `providers set default daily_internal ollama` was accepted and would have sent the daily report to the intent model. Narration took the daily report's provider, and the three intent calls were pinned to Ollama in code (issue #163).

### Added

- Every provider entry in `config/ai_settings.json` declares `accepts`, and every call type declares `instructions` (`system_prompt`, `modelfile` or `raw_prompt`). Both are required. A route, fallback, `--provider` override or `providers set default` naming a provider that does not accept the call's `instructions` is refused
- `application_functions` entries take the same routing keys as `report_types` entries
- `docs/AI_SETTINGS_GUIDE.md` § Which providers can serve a call

### Changed

- Narration routes by its own `application_functions.daemon_narration` entry instead of `daily_internal`'s
- `intent_parse`, `task_match` and `note_dedup` route by their own entries; the EOD availability check before task matching and note dedup checks the provider that call routes to
- A route naming a provider with no `providers` entry refuses to load instead of failing at the first call
- `ProviderManager.generate()` always requires a call type, and refuses an override that cannot serve it

### Removed

- `ProviderManager.configure_report_type()` and `set_fallback_mode()`, which only tests called
- `NoteCondenser.condense_meeting()`'s unused provider override

Suite: 1105 passed (baseline 1075 passed).

## [1.37.0] - 2026-10-02

Each command decided for itself which provider and report-type names it accepted: hand-written lists in `reports`, `notes` and `meetings`, the provider registry in `providers test` and `costs`, the `ProviderType` enum in `providers set default`, and nothing at all in `email assign`. So `monthly_executive` and `ollama` were rejected by commands that should have taken them, and a provider's name was written by hand in several places in code (issue #154).

### Changed

- Every provider argument accepts exactly the providers configured under `providers` in `config/ai_settings.json`, and every report-type argument exactly the keys under `report_types`. This covers `reports`, `notes costs`, `meetings costs`, `providers test`, `costs` and `set default`, and `email assign`/`unassign`
- `--provider` on `reports preview` and `save` runs on the provider it names; any name other than `claude` no longer falls through to Gemini
- An unknown provider or report type prints one `Error:` listing the valid names and exits 1, in place of Click's exit 2 on `providers test`, `costs` and `set default`
- A provider's name is written once, in its class's `provider_type`; `PROVIDER_REGISTRY` is built from those declarations
- A key under `providers` that is not a provider name, or has no provider class, refuses to load whether or not it is enabled, and malformed `ai_settings.json` raises a configuration error naming the file
- `reports costs --type` is case-sensitive, like every other report-type argument
- `providers set default` writes the provider name lowercased
- `docs/AI_SETTINGS_GUIDE.md` describes adding a provider with its `ProviderType` member

### Removed

- `ProviderManager.get_registered_provider_names()`
- `narrate()`'s unused provider override
- `ConfigLoader.get_api_key`, which had no caller
- `OllamaProvider.name`, `display_name` and `cost_structure`, which had no reader

Suite: 1075 passed (baseline 1043 passed).

## [1.36.0] - 2026-10-01

A report template's AI settings lived in several places that disagreed: provider fields in every template file, a provider list in the template field definitions, a second routing reader in the config loader, and hardcoded defaults inside `ProviderManager`. Only `config/ai_settings.json` `report_types` decided anything, and `monthly_executive` had no entry there at all (issue #150).

### Added

- `monthly_executive` has a `report_types` entry, so it can be generated
- `workmain reports preview` honours `--provider`, and prices the preview at the routed provider's configured rates, up to the template's `max_tokens` cap
- A provider disabled because it could not be constructed, such as one with no API key, says why instead of suggesting `enabled: true`

### Changed

- A report type routes only through its own `report_types` entry. An unconfigured report type raises `ConfigurationError` naming the entry, instead of falling back to Claude then Gemini
- `primary_provider` is required and must be a `ProviderType` name; `fallback_provider` is optional, and absent or `null` means no fallback
- `workmain providers list` shows every configured report type, read from the configuration
- `workmain providers set default` validates provider names without loading the provider configuration, so it can repair an entry that no longer loads

### Removed

- Provider fields from the report templates, `templates/fields/field_definitions.json`, the template validator, `templates show` and `templates create`
- `ConfigLoader.get_ai_provider_for_report`, `TemplateLoader.get_template_info` and the `ai_settings` schema in `ConfigValidator`, all of which read keys that do not exist
- The unread `tags_include` and `tags_exclude` keys from every `report_types` entry

Suite: 1043 passed (baseline 1027 passed).

## [1.35.1] - 2026-10-01

Four tests searched a command's rendered terminal output for what the command decided, so their results depended on the terminal width and on how wide live database ids had grown. One failed on every run once the `notes` id sequence passed 100,000 (issue #156).

### Fixed

- The `tasks list` and `reports history` tests check the rows each command passes to its table, not the rendered table text
- The `slack post weekly` test checks that no post prompt is offered for an unconfirmed report, and matches its message regardless of line wrapping

Suite: 1027 passed (baseline 1026 passed, 1 failed).

## [1.35.0] - 2026-09-29

Ollama was configured and constructed differently from Claude and Gemini: its model build sources sat loose in `config/`, and three sites built an `OllamaProvider` from hardcoded values, two of them inside a handler that hid configuration faults (issue #122).

### Changed

- Each provider's request payload policy moves to `config/providers/<name>/settings.json`. `config/providers/_template/` shows the layout for a new provider
- The intent model's only build source is `config/providers/ollama/models/workmain-intent/Modelfile`, which matches the deployed `workmain-intent:latest`. `config/intent_parse_prompt.json` and `config/intent_parse_system_prompt.txt` are deleted, and `IntentParser` no longer loads either
- The daemon no longer pre-loads the Ollama model at start; loading it after a model-server restart is the model server's job
- Daemon start loads the provider manager, so a broken provider configuration fails the start instead of the first Slack message
- `CLAUDE.md` § Local Model Definitions replaces § Intent Parser Config, and `docs/AI_SETTINGS_GUIDE.md` documents the layout. The stale Phase 13-1 Ollama activation checklist is deleted

### Fixed

- The EOD task-match and note-dedup steps obtain Ollama through `IntentParser.is_available()` instead of building a provider from literals, so a configuration fault is reported by the step instead of silently falling back to keyword matching
- `OllamaProvider.check_availability()` requires the configured model's exact tag, so a server holding only another tag of the model is no longer reported available

## [1.34.2] - 2026-09-28

Request temperature and token caps came from Python defaults and call-site literals that no configuration could change, and Gemini's temperature was read off each request through a `"from_request"` sentinel that resolved to an unchosen 0.7 (issue #127).

### Fixed

- Every call type's `max_tokens` is declared in `config/ai_settings.json`: on each `report_types` entry, and in a new `application_functions` block for daemon narration, intent parse, task match and note dedup. `ProviderManager.get_max_tokens()` is the one lookup, and a missing or invalid cap raises `ConfigurationError` naming the entry instead of inheriting a default
- `max_tokens` means the total output ceiling, thinking plus answer, on every provider
- Gemini's temperature (0.3) and thinking level (`thinking_level: high`) are literals in `config/providers/gemini_settings.json`; the `"from_request"` sentinel is gone
- `GeminiProvider.check_availability()` builds its request through the same helper as `generate()`, so the probe carries the payload policy
- `GenerationRequest.max_tokens` is required, `GenerationRequest.temperature` is removed, and `OllamaProvider`'s 512 fallback is removed
- `workmain providers test` sends a 512-token cap, sized so Gemini's thinking cannot consume it before the answer
- Daemon narration logs the exception when it falls back to plain text

### Changed

- Report caps raised to 16000, note condensation to 4000 and narration to 2000, to leave room for Gemini thinking
- Gemini runs on `gemini-3.6-flash`
- `max_tokens` and `temperature` removed from template metadata, which nothing read
- `ReportGenerator.generate_section()`, which had no caller, is deleted
- `docs/AI_SETTINGS_GUIDE.md` documents the caps, `application_functions` and Gemini's policy keys

## [1.34.1] - 2026-09-28

A provider constructed outside `ProviderManager` carried an empty payload policy and failed deep inside `generate()` — as a `KeyError` reported as a generation error, or, in Claude's `check_availability()`, as an unexplained `UNAVAILABLE` (issue #130).

### Fixed

- `BaseProvider.__init__` refuses construction when the policy it is given lacks a key the provider declares in `REQUIRED_POLICY_KEYS`, raising `ConfigurationError` naming each missing key before the vendor client is built
- `ProviderManager` passes the policy at construction instead of attaching it afterwards, and its pre-construction check and the constructor share one comparison, `BaseProvider.missing_policy_keys()`
- The four live-API tests in `tests/test_ai_clients.py` that failed whenever API keys were present now pass: every live test obtains its provider from `ProviderManager`
- Model-required tests construct with a valid policy and match the model message, so they fail on the model and not on the policy

### Changed

- `OllamaProvider.__init__` accepts the `policy` argument its siblings accept
- `docs/AI_SETTINGS_GUIDE.md` states that application code obtains providers from `ProviderManager`, and names `REQUIRED_POLICY_KEYS` as the only place a provider's required keys are listed

## [1.34.0] - 2026-09-25

A process rule stated in a module docstring was read as project policy by two
roles in two sessions, and four real failures reached `main` and the running
daemon. This closes the class rather than the instance (issue #134).

### Changed

- `docs/DEVELOPMENT_STANDARDS.md` §1.5 gains a repo-wide bullet stating by
  class that text travelling with the code says what a thing does and never
  carries a process rule; `CLAUDE.md` and that document are the two homes. It
  records the failure it exists for, so a later reader can tell it from style
  advice
- §3.1 states the one-line-summary-plus-description shape for a module header
  and excludes terminal commands, flags, terminal invocations, triggers and
  inventories by name, while permitting a header to name an environment
  variable the module reads or the API call that yields an instance
- §3.4 states which `__init__.py` gets imports and `__all__` and which is a
  package marker that gets only a docstring, with the test that decides
- §3.5 retitled to Function and class docstrings and scoped so it cannot be
  read as governing a module header; §5.6's docstring bullet scoped to the
  Click command function, whose docstring is its `--help`
- Every tracked file across `tests/`, `workmain/`, `automation/`, `scripts/`
  and `config/` surveyed once by `scripts/rule_census.py` and adjudicated by
  Ray row by row — 699 rows, 420 of them left as is with a recorded reason
- `tests/test_ai_clients.py`'s `SKIP_API_TESTS` and `Run with:` docstring
  lines removed — the instance that caused this
- `workmain/ai/providers/{claude,gemini}.py` module headers restated
  descriptively, naming the consequence the imperative omitted
- `automation/issue_validator.py`'s invocations moved from its module
  docstring to an argparse epilog, so `--help` renders them on separate lines
  instead of the collapsed paragraph the default formatter produced

### Removed

- `__main__` blocks from all twelve tracked test modules carrying one, and the
  five in-module runners behind them. `run_all_tests()` in
  `tests/test_ai_clients.py` called nine of that module's thirty-three tests
  and printed `ALL TESTS PASSED`
- `CONTRIBUTING.md`, empty since creation and a third named home for text the
  two homes own

### Added

- `scripts/rule_census.py` — one-time census surveying `git ls-files` across
  the five trees, reporting every file with its candidate rows or an explicit
  no-hit row stating what was read


## [1.33.0] - 2026-09-03

### Changed

- **Vendor SDKs pinned and upgraded (#126).** `anthropic` 0.75.0 → 1.3.0 and `google-genai` 0.3.0 → 2.22.0, both previously declared as version floors. Every dependency in `requirements.txt` is now an exact pin: `google-auth`, `pydantic` and `httpx` move the minimum distance the upgrade forces, `icalendar` pins at the version already installed, and `google-api-core` — the transitive Google Drive and Docs depend on — is declared for the first time. The stale version-history block at the top of `requirements.txt` is gone.
- **`setup.py` no longer declares dependencies.** Its `install_requires` listed seven packages against `requirements.txt`'s thirty, with floors two majors stale; `README.md` now installs `requirements.txt` before the editable install. The version literal and the runtime/dev split remain #107's.
- **Report providers switched to Claude.** `daily_internal` and `weekly_client` now run primary `claude`, fallback `gemini`, while the Gemini output problems are open. Operational change, unrelated to #126. `note_condensation` stays on `gemini`.

### Fixed

- **Gemini rate-limit handling (#126).** `GeminiProvider` caught `google.api_core.exceptions.ResourceExhausted`, which the `google-genai` SDK has never raised — the handler was dead in both `generate()` and `check_availability()`, and 429s were being classified by a `"quota"`/`"rate"` substring test on the error message. That test also misread any failure whose message contained *generate*. Both handlers now branch on a single typed predicate over `google.genai.errors.APIError.code`.
- **A permanently-rejected Gemini request is no longer retried.** A 4xx other than 408, 409 and 429 raises immediately instead of retrying three times, matching `ClaudeProvider`.

## [1.32.0] - 2026-09-02

### Added

- Per-provider request payload policy in `config/providers/<name>_settings.json`
  — what each provider *sends*, never what a model *supports*. `ai_settings.json`
  keeps which provider and how it is orchestrated; no key appears in both.
  Values are the vendor's own parameter shapes, passed through verbatim.
- `REQUIRED_POLICY_KEYS` on each provider class; `ProviderManager` validates the
  policy before construction, so an absent, unparseable or incomplete policy
  raises `ConfigurationError` instead of silently disabling the provider.

### Fixed

- `ClaudeProvider` could not run a current-generation model. It sent
  `temperature` on every request, which Claude Sonnet 5 and every model from
  Opus 4.7 forward reject with HTTP 400. The payload now carries no sampling
  parameter and sets `thinking: {"type": "disabled"}` explicitly, so
  `max_tokens` bounds response text on any model and no call site needs a
  budget audit. `generate()` and `check_availability()` build from one helper.
- A permanently invalid request was retried three times. A 4xx other than 408,
  409 and 429 now fails on the first attempt with the API's own message; 5xx
  and connection errors keep the existing backoff.
- `_FALLBACK_MODEL` removed from both `ClaudeProvider` and `GeminiProvider` —
  a hardcoded copy of a config value that had already gone stale. `model` comes
  from config or the provider refuses to construct.

### Changed

- `config/ai_settings.json` names `claude-sonnet-5` at $2/$10 per MTok. Unread
  `default_max_tokens` and `default_temperature` keys deleted.
- `docs/AI_SETTINGS_GUIDE.md` is the single live home of the two-file ownership
  boundary; adding a provider is four steps, not three.

Suite: 988 passed (baseline 972).

## [1.31.0] - 2026-09-01

### Changed
- One module, `workmain/daemon/conversation_state.py`, now owns every piece of Slack DM conversational state: pending confirmation actions (`PendingAction`) and in-progress T5 EOD sessions (`SlackEodSession`, moved here from `slack_eod.py`). `ConversationStore` holds both in memory under one lock, mirrors the whole state to one `conversation_state.json` on every mutation, and reads it once at daemon start — pruning both TTLs and unlinking the legacy `eod_session.json`.
- The Block Kit button value is now an opaque correlation id rather than the serialized action, so a long note or correction can no longer exceed Slack's 2000-character cap, and the action that executes comes from the store rather than round-tripping through the client. Delivered ahead of issue #102, which owned it.
- `_execute_action()` posts `result.message or 'Action completed.'`, so an empty result message can no longer reach Slack as an empty DM on the text path.
- All four daemon state files are written atomically — `write_json_atomic()` in `state_io.py` writes a temp sibling, flushes, fsyncs and renames, and owns parent-directory creation. `last_inspection.json`, `scheduled_jobs.json` and `acknowledgments.json` adopted it alongside the new file.

### Fixed
- Clicking Approve and then typing an affirmative executed the same action twice, writing duplicate records: the block-action path executed straight from the button value and never cleared the pending action. `take_pending()` is now the single function that consumes a pending record, called by the text path, the approve branch and the reject branch, and atomic under the store's lock.
- The EOD error branch discarded a session from memory without clearing the persisted file, so the next daemon start offered to resume a session that had been discarded as broken. Discarding is now one call that clears both.
- A pending action had no expiry, so an offer made in the morning executed on any later affirmative. It now expires after 15 minutes.
- `SlackEodSession.pending_action` was an unguarded read-modify-write consumed on a different inbound message from the one that set it, so two affirmatives arriving together could both execute an inline correction. Both sides now go through the store under the lock.
- Advancing onto a long-running EOD step (`task_match`, `note_dedup`) persisted nothing until the background thread finished, so a daemon killed inside that window restored a session that re-ran a step the operator had already advanced past.
- A pending action offered before `start eod` survived the whole session and could still fire afterwards.

Suite: 972 passed (baseline 953).

## [1.30.0] - 2026-08-31

### Changed
- Every self-invocation of the `workmain` binary now routes through one hardened runner, `workmain/utils/self_invoke.py`. It resolves the binary absolutely, takes a required per-call `timeout`, captures stdout/stderr as text by default, and returns a `WorkmainRun` reporting a timeout or a non-zero exit instead of hanging or raising. All 14 `subprocess.run` sites in `workmain/workflows/eod_workflow.py` and the one in `reports resend` were converted; `_resolve_workmain_bin()` / `_WORKMAIN_BIN` and both `import subprocess` statements were removed.
- A child that exceeds its timeout now fails its EOD step, including at the sites that previously ignored the exit code entirely (the `clockify sync push` retry and the time-entry review loop) and the condense site that only warned. A non-zero exit keeps each site's existing retry, skip or fatal policy unchanged.
- Captured stdout is echoed where the operator was reading the child's screen output, and non-empty captured stderr is always echoed so the warn-and-continue sites no longer lose it.
- The three sites whose child can prompt — `meetings condense`, `gdocs upload all`, `slack post weekly` — capture only when the workflow is non-interactive, so the prompt still reaches a terminal.

### Fixed
- `reports resend` invoked the bare name `workmain`, which does not resolve under systemd, and passed no timeout.

Suite: 953 passed (baseline 934).

## [1.29.0] - 2026-08-03

File Header Removal — six gates on `feature/file-header-removal`, retiring
per-file version metadata headers in favor of PEP 257 module docstrings,
with git (tags, commit history, `CHANGELOG.md`) as the sole version record.

### Changed

- Gate 0 — back-filled 9 pre-1.0/1.2.0 releases (`0.1.0`–`0.8.0`, `1.2.0`)
  into `CHANGELOG.md` from `__version__.py`'s docstring, closing the gap
  before any release history could be lost to Gate 4's trim
- Gate 1 — stripped version metadata headers (title/version/date, and
  `Version History:` blocks where present) from 96 files in `workmain/`,
  down to a PEP 257 module docstring; four files with post-block prose
  (`prompt_builder.py`, `report_generator.py`, and their `tests/`
  counterparts handled in Gate 2) retained that prose
- Gate 2 — same transform across `tests/` (60 files; `tests/__init__.py`
  was empty and never in scope, correcting the spec's "61" count).
  `test_recurring_meetings.py` hand-handled per the spec's sole enumerated
  exception — its two-line prose opener preserved, its orphaned
  `Version:`/`Date:` lines (stranded between the two transform rules)
  removed explicitly
- Gate 3 — same transform across `scripts/` (13 files); replaced
  `task_pool_stale_dismissal_20260728.py`'s `argparse` `description=__doc__`
  with an explicit inline description string, since the docstring text it
  depended on changed — the sprint's one intentional behaviour change
- Gate 4 — trimmed `workmain/__version__.py` to the version constant plus a
  short docstring pointing at `CHANGELOG.md`; removed ten unused
  package-level `__version__` constants (zero consumers repo-wide)
- Gate 5 — reconciled `docs/DEVELOPMENT_STANDARDS_REVIEW.md` (ten sections
  instructing the retired header/version-history/package-`__version__`
  practice, rewritten or deleted) and `CLAUDE.md` (Critical Rule 1 now
  names the PEP 257 module docstring standard; Role 1 gains documentation
  conflict-resolution authority; Deep Reference Docs table updated)
- Gate 6 — repo-wide verification: zero remaining `Version History` blocks
  outside `scripts-deprecated/` (out of scope); AST-equality proof that no
  file changed outside its docstring beyond the one Gate 3 exception;
  metadata-residue scan caught two lines of legitimate migration-provenance
  prose in `workmain/ai/providers/claude.py` and `gemini.py`
  (`"Migrated from ... vN.N."`) that matched the scan's `*.py vN` pattern
  without being stranded metadata — removed by hand rather than widening
  the pattern, since the sentences added no information beyond git history
- Net: 170 files changed across `workmain/`, `tests/`, `scripts/`;
  ~3,260 lines removed, all of it recoverable from git. Test suite held
  flat at 934 passed throughout all six gates

## [1.28.0] - 2026-07-29

Task_Match_Data_Integrity Sprint (Items #71, #67, #70, #66) — four gates
on `feature/task-match-data-integrity`, following Item #69's write-path
convergence.

### Fixed

- Gate 0 (Item #71) — `note_dedup` (EOD Step 3d) added to `eod.py`'s
  `VALID_STEPS`, closing a wiring gap that made the step un-skippable via
  `--skip note_dedup` and a hard daily EOD blocker once Item #69 converged
  the write path
- Gate 1 (Item #67) — `tasks list --all` redefined as a pure row-cap
  override (`limit=0`), independent of `--status`; the header is now
  truncation-honest (`N of M found` vs. `N found`); `--status` alone
  controls status filtering, including a new `all` value; the deprecated
  `carryover` command is retired, including its CLI quickstart help
  reference. Step 3c's attempt-set query and its "N active tasks
  remaining" summary, plus three Slack task-resolution queries in
  `action_executor.py` (`update_task`/`defer_task`/`deduplicate_task`),
  all silently capped at the newest 20 active tasks — all four now pass
  `limit=0`
- Gate 2 (Item #70) — one-time data repair for the active task pool:
  migration 023 backfills 31 orphaned carry-forward notes missing a
  `task_status` row (idempotent, same logic as migration 015); a reviewed
  one-off script (`scripts/task_pool_stale_dismissal_20260728.py`)
  dismissed 141 stale active `task_status` rows (`id <= 147`, the
  original migration-015 backfill's contiguous id range), both gated on
  an explicit preview-then-approve step. Active pool: 143 → 37. This is
  the structural fix for the Item #69 regression that spiked Step 3d's
  note-dedup pair count to 574
- Gate 3 (Item #66) — `generation_options` gains `format: "json"` on
  `parse_task_match()`/`parse_note_duplicate()`, popped by
  `OllamaProvider` to the top-level payload key mirroring the existing
  `raw` treatment (previously fed through to the wrong, nested location).
  Match candidates carry a path-attribution tag (`"llm"`/`"keyword"`),
  rendered as `[LLM]`/`[keyword]` on both the interactive CLI display and
  the non-interactive PAUSED block (Slack/daemon surface), with no change
  to the underlying confidence/score value on either path

### Known Issues (carried to Backlog Item #72)

- Live verification (2026-07-29) showed `format: "json"` cut
  `parse_task_match`'s malformed-response rate to ~0 but pushed
  `parse_note_duplicate`'s rate to ~90%+ (up from the pre-fix ~1-in-5) —
  likely Ollama's JSON-grammar mode emitting multi-line/indented JSON
  that exceeds the 64-token budget before the object closes, compounded
  by `parse_note_duplicate`'s prompt never specifying the expected JSON
  keys the way `parse_task_match`'s does
- Item #62's AC3 (induced-timeout test) remains unmet: organic demotion
  was observed live on Step 3c, but Step 3d's malformed responses are
  absorbed silently inside `IntentParser` before a `ProviderError` ever
  reaches `eod_workflow`'s demotion logic, so that path still has zero
  live proof
- Item #62's AC8 (raw-mode correctness in real flow) is now met: a staged
  known-completed carry-forward task matched at 1.00 confidence via the
  LLM path and completed successfully, live-verified 2026-07-29

### Added

- `tests/test_eod_pipeline.py`: `test_skip_note_dedup`;
  `tests/test_task_lifecycle.py`: `TestTasksListCapAndCarryoverRetirement`
  (`--all`/`--status` decoupling, truncation-honest header, `carryover`
  removal); `tests/test_eod_workflow.py`: `TestStep3cUncappedQueries` and
  `TestCandidatePathTag`; `tests/test_action_executor.py`:
  `TestActionExecutorTaskResolutionUncapped`; `tests/test_ollama_provider.py`
  and `tests/test_intent_parser.py`: JSON-format top-level promotion
  coverage — 921 → 934 tests total, 0 regressions

## [1.27.0] - 2026-07-28

### Added

- `notes_service.apply_cf_hook_on_create(session, note)` and
  `apply_cf_hook_on_tag_update(session, note_id, old_tags, new_tags)` —
  the sole remaining callers of `TaskStatusRepository.ensure_active()`/
  `.set_dismissed_by_tag_removal()` in the codebase, relocated verbatim
  from the `notes.py` CLI layer. `time_entry_service.py` imports both.
- `notes_service.create_note()` gains a `created_at: Optional[datetime]`
  parameter, forwarded to `NotesRepository.create()` (repo already
  supported it; the gap was service-layer only)
- `notes_service.update_note()` — general note update (content, tags,
  meeting_id, project_id) issuing one repo call and firing the
  CF-transition hook when tags change; replaces `notes edit`'s prior
  split update calls
- `time_entry_service.create_paired_time_entry(session, note, ...)` — the
  TimeEntry half of a meeting/condensed/Clockify Note+TimeEntry pair.
  `meeting_id` and `client_id` are derived from the already-created
  `Note`, never independently resolved, so the pair cannot diverge
- `note_condenser._compute_condensed_tags(source_notes)` — classifies a
  condensed summary's output tags from the actual tag composition of the
  notes it condensed (mixed internal + client-facing sources
  conservatively collapse to `['internal-only']`; all-info-only or
  no-routing-tag sources resolve to `['info-only']`; a lone `['both']`
  source now correctly votes on both axes). `condense_meeting()`'s two
  return paths (early "Attended `<Meeting>`" fallback and the AI-summary
  path) both now return `(summary, resolved_tags)`
- Interactive per-entry tag prompts added to surfaces #2 (meeting
  time-entry follow-on), #8 (meetings-flow time-entry note), and #12
  (Clockify import pull), mirroring `notes log`'s existing per-line
  prompt. Clockify's prompt is gated on `pull_entries(interactive=...)`
  threaded through to `_import_clockify_entry()`; a non-interactive pull
  skips the prompt and applies the standard `['internal-only']` default
  rather than blocking

### Changed

- All twelve H3 note-write surfaces now route through
  `notes_service.create_note()`, `time_entry_service.create_time_entry()`,
  or `time_entry_service.create_paired_time_entry()` — no file outside
  `notes_service.py`/`time_entry_service.py` calls
  `NotesRepository.create()`/`TimeEntriesRepository.create()` directly
  (verified via Gate 7's two-part close-out audit)
- `client_id` (auto-resolved active client) now stamps consistently on
  every paired-write surface, including Clockify import — fixes the
  NULL-on-five-surfaces divergence (#5, #7, #8, #9, #12)
- #2/#8/#12's hard-coded `tags=['both']`/`tags=['internal-only']`
  literals replaced with the caller-specified tag from the new prompts
- #7's additional-note `source` now defaults to `'meeting'` — was
  silently `'ad-hoc'` via omission
- CLAUDE.md: new "Note Write-Path Convergence — Source of Truth"
  subsection under Key Design Decisions; corrected the stale "671
  passing" test-suite reference in the Architecture section to 921

### Fixed

- #4/#9's condensed-summary output tag now reflects the actual tag
  composition of the notes it condensed, instead of an unconditional
  `['both']` regardless of source-note audience

## [1.26.1] - 2026-07-25

### Fixed

- Hotfix Item #62 — `parse_task_match()`/`parse_note_duplicate()`
  total-failure stabilization. EOD Step 3c (carry-forward task matching)
  timed out on every item in production: the novel ~2,400-token
  task-match/note-dedup prompt exceeded Ollama's 30s socket timeout on CPU
  inference, a bare `TimeoutError` bypassed provider-error wrapping so it
  was never caught as a `ProviderError`, and the `/api/tags` availability
  probe kept the keyword-matching fallback structurally unreachable
- `OllamaProvider.generate()` now supports a per-call `raw: true` mode
  (`generation_options={"raw": True}`), popped out of the options dict
  into the top-level payload key — bypasses the Modelfile-baked SYSTEM
  block for callers that opt in. `parse_task_match()` and
  `parse_note_duplicate()` set it (prompt drops from ~2,400 to ~600
  tokens); `IntentParser.parse()` (Slack path) is unchanged — it still
  requires the baked SYSTEM block
- Bare `TimeoutError` in `OllamaProvider.generate()` now wraps into
  `ProviderUnavailableError` (`from e`), joining the existing
  `urllib.error.URLError` handling in the provider-error hierarchy
- `parse_task_match()`/`parse_note_duplicate()` no longer swallow
  provider failures into a silent no-match dict — a `ProviderError`
  propagates to the caller. Malformed-output handling widened to
  `(json.JSONDecodeError, ValueError, TypeError)` to also catch
  `float(None)` on a null confidence value
- EOD Step 3c/3d (`_run_task_match_step()`/`_run_note_dedup_step()`) each
  demote their own local `ollama_available` flag to `False` on the first
  `ProviderError` from a generate call, print a CLI-visible warning
  (including the exception's cause chain), and fall through to the
  keyword matcher for the item that raised and every remaining item in
  that step's loop — no item is silently skipped

### Added

- `tests/test_intent_parser.py`: `TestParseTaskMatchAndNoteDuplicateRawMode`
  (6 tests); `tests/test_eod_workflow.py`: `TestProviderErrorDemotion`
  (4 tests); `tests/test_ollama_provider.py`: 3 tests for raw-mode payload
  placement and timeout wrapping — 13 new tests total (869 → 882)

## [1.26.0] - 2026-07-25

### Added

- `workmain/utils/editor.py` — `edit_in_editor(seed_text, report_fn)`, the
  single shared `$EDITOR` helper replacing three independent copies
  (`reports.py:_edit_in_editor`, `eod_workflow.py:_eod_edit_in_editor`,
  `slack.py:_edit_in_editor`); failure/output rendering stays per-caller
  via the `report_fn` callback
- `ReportsRepository.apply_correction(report_id, edited_body, note=None)`
  — sole write path for `corrected_content` + `status='corrected'` (+
  optional `correction_note`) from all in-scope CLI/EOD call sites;
  delegates to `set_correction_note()` internally when `note` is truthy
- `eod_workflow._run_report_review_step()` — shared parametrized
  generate-or-reuse + interactive `[v/e/c/s]` review implementation behind
  both `_run_report_step` and `_run_weekly_report_step`, and now also
  `slack.py:slack_post()`
- `tests/test_report_correction.py`: `TestApplyCorrection`,
  `TestReportCorrectCLI`, `TestWeeklyClientPromptGeneration`;
  `tests/test_eod_workflow.py`: `TestReportReviewStepCollapse`,
  `TestReportReviewStepEditBranch`; `tests/test_slack.py`:
  `TestSlackPostWeeklySharedRunner` — 29 new tests total (840 → 869)

### Changed

- G2 (the already-confirmed/corrected pre-check in the EOD report review
  step) no longer short-circuits with a silent skip. Generation is skipped
  but the existing report is loaded into the same reload +
  `[v/e/c/s]` menu used after a fresh generation, for both daily and
  weekly reports. G3 (non-interactive guard) unchanged — the Slack EOD
  (bidirectional daemon) non-interactive path is unaffected
- `reports.py:report_correct()` and both EOD `[e]dit` branches now write
  through `edit_in_editor()` + `apply_correction()` instead of setting
  `corrected_content`/`status`/`correction_note` directly
- `slack.py:slack_post()` — the entire generate → preview → `[y/n/e]` →
  own-editor → upsert-with-no-status sequence replaced by a call to the
  shared review runner (parametrized identically to weekly's Friday
  config), followed by a separate delivery step that posts only when the
  review ends `confirmed`/`corrected`; updates
  `slack_message_ts`/`slack_channel`/`slack_workspace_name` on the same
  row the review produced — no second upsert, no second row. A Thursday
  draft and a later Friday weekly review remain two independent rows on
  their own actual dates — no anchor-date/cross-row lookup was added
  (explicitly decided against)
- `report_generator.generate_report()` — the `weekly_client`-only branch
  collapses to a single unconditional `build_prompt()` call for every
  template type

### Fixed

- Weekly `weekly_client` generation no longer takes a lean
  "confirmed-substitutive" path that discarded the template's structure
  and per-section tag filtering whenever all five weekdays' daily reports
  were confirmed — that path leaked `internal-only`/`info-only` content
  into client-facing output and was unreachable from the Thursday Slack
  draft regardless. Weekly generation now always goes through
  `build_prompt()`, the already-correct, already tag-filtered,
  already week-scoped path. Resolves Backlog Item #46 in full (all three
  gaps) as a side effect of removing the code path that caused them, not
  by patching each gap individually

### Removed

- `PromptBuilder.build_weekly_prompt()` and
  `ReportsRepository.get_confirmed_dailies()` — the confirmed-substitutive
  branch and its only production caller
- `reports.py:_edit_in_editor`, `eod_workflow.py:_eod_edit_in_editor`,
  `slack.py:_edit_in_editor` — superseded by the shared
  `workmain/utils/editor.py:edit_in_editor()`
- `slack.py`'s `_run_generation()`, `_staged_report_path()`,
  `_show_preview()`, and the `slack post weekly --regenerate` flag — the
  staged-file staleness check and its own generate/preview logic have no
  equivalent under the shared review runner's G2 confirmed-report
  re-review design

## [1.25.1] - 2026-07-17

### Added

- `ReportsRepository.get_filtered()` — status/report_type/report_date/
  `updated_after` floor/`search` (ILIKE, `correction_note` only)/`limit`;
  ordered `updated_at` DESC, `id` DESC; additive only, no changes to
  `list_reports()` or any other existing method
- `_validate_report_type()` (`reports.py`) — extracted from
  `_report_list_impl`'s inline `VALID_REPORT_TYPES` check; shared by
  `reports list`/`history` and `reports corrections`
- `format_correction_display()` (`reports.py`) — plain-text per-row
  formatter for `reports corrections`, replacing the truncated Rich Table
- `reports corrections` gains `-s/--search`, `-n/--limit` (default 20),
  `-R/--type` (validated, does not lift the window), `--all` (bypasses
  window and limit)
- `reports show <id>` (ID path) renders `corrected_content` in a
  "Corrected Version" panel, between the content panel and the
  `correction_note` line, when non-null
- `tests/test_reports_corrections.py` (new file); 25 new tests total
  (815 → 840)

### Changed

- `reports corrections` — default window is now 7 days on `updated_at`
  (correction recency), mirroring `notes_list`'s window/lift mechanics
  exactly; sort fixed to `updated_at` DESC, `id` DESC (was `report_date`
  DESC); now calls `ReportsRepository.get_filtered()` instead of querying
  the ORM directly; display moved from a 60-char-truncated Rich Table to
  a full-text block format grouped by correction date

### Fixed

- `reports corrections` previously sorted by `report_date` (subject date)
  instead of correction recency, had no search/type/limit filters, and
  truncated `correction_note` to 60 characters in a Rich Table — see
  `HOTFIX_ITEM56_REPORTS_CORRECTIONS_SPEC_v1_2.md`. Closes Item #56.

## [1.25.0] - 2026-07-16

### Added

- `workmain/daemon/state_io.py` (new) — `daemon_state_path()`,
  `write_last_inspection()`, `read_last_inspection()`, `matches_target_date()`,
  the shared last_inspection.json read/write primitives consolidating what
  were two independent writers in `daemon.py` and `eod_workflow.py`
- `tests/test_state_io.py` (new file); 18 new tests total (797 → 815)

### Changed

- `daemon._get_unresolved_observations()` — now takes a required
  `acceptable_dates` param and returns `(observations, notice)` instead of a
  bare list; `notice` is non-`None` when the state file is stale or missing
- `scheduler.job_workday_start()` — computes `acceptable_dates` as
  `[target_date, previous_working_day(target_date)]` (the latter guarded by
  `try/except ValueError`, falling back to today-only with a logged warning
  on failure); prepends the notice to the briefing body when present instead
  of silently rendering zero observations
- `notifications.py` `status` command and `eod_workflow.py` Step 3c
  (`_run_task_match_step()`) — freshness comparisons refactored onto
  `state_io.matches_target_date()`; no behavior change to either
- `_daemon_state_path()` kept as a re-export
  (`_daemon_state_path = state_io.daemon_state_path`) — still used by
  `_write_scheduled_jobs()` and `_get_unresolved_observations()`

### Fixed

- T1 morning briefing previously rendered zero observations silently
  whenever `last_inspection.json` was stale or missing (no freshness check
  existed); it now renders an explicit notice naming the actual last
  recorded date, or "No inspection data available"

## [1.24.2] - 2026-07-13

### Added

- `workmain/utils/date_format.py` — `format_date_display()`, extracted from
  `cli/commands/slack.py`'s private `_format_date_display()` (both existing
  call sites migrated)
- `daemon._get_unresolved_observations()` — returns per-observation
  `{'type', 'message'}` dicts from `last_inspection.json`, replacing
  `_count_unresolved_observations()`'s bare count
- `tests/test_utils_date_format.py` (new file); 6 new tests total (791 → 797)

### Changed

- `build_morning_briefing()` — new required `target_date` first parameter
  (rendered as its own date line); `unresolved_count: int` parameter replaced
  with `observations: list`, rendered as `[type] message` bullets instead of
  a bare count. Section fully omitted when `observations` is empty (parity
  with old zero-count omission behavior).
- Closes Item #50's two remaining ACs in `FEATURE_BACKLOG.md` v5.31

### Fixed

- Morning briefing's unresolved-observations input was left as a leftover
  count-only value when meetings/tasks were wired to real data in the prior
  sprint's Gate 4, and no date was ever threaded into the briefing at all.
  Both symptoms shared one root cause: incomplete content-assembly relative
  to Item #50's own AC.

## [1.24.1] - 2026-07-09

### Added

- `NotesRepository.get_most_recent_since(since)` / `TimeEntriesRepository.get_most_recent_since(since)`
  — most recently created row with `created_at >= since`, or `None`
- `TimeEntriesRepository.create()` — `created_at` override parameter, mirroring
  `NotesRepository.create()`'s existing pattern
- `tests/test_time_entries_repo.py` (new file); 14 new tests total (777 → 791)

### Fixed

- Item #58 — T4 check-in no longer fires while the user has logged recent
  activity. `_send_t4_checkin()` now checks `notes`/`time_entries` for
  activity within the last `t4_max` minutes (default 90) at actual fire time;
  on a hit, the DM is suppressed and `_reschedule_t4_checkin()` is called
  again unmodified — no fixed interval, a fresh random delay is drawn on
  every cycle including suppressed ones. Named in
  Operations_Config_Correction_Sprint Gate 1's own scope but never delivered
  until now (see `HOTFIX_ITEM58_ACTIVITY_GAP_SPEC_v1_2.md`).

## [1.24.0] - 2026-07-08

### Added

- `workmain/utils/time_parser.py` — `parse_time()`, `parse_duration_hours()`,
  extracted from `TimeEntriesRepository` (non-breaking delegator shim, all 13
  existing call sites untouched)
- `ScheduleService` — single authority for `is_working_day()`,
  `is_working_hours()`, `get_t4_interval()`, `previous_working_day()`
- `MeetingsRepository.get_active_for_date()` — cancelled meetings excluded
  from inspection and pre-meeting reminders; `get_by_date()`/`get_today()`
  remain unfiltered by design for show surfaces (OQ2)
- `wsl-notify` and `slack` as first-class delivery methods; content assembly
  decoupled from delivery
- `workmain schedule set`/`config` command surface — accepts flexible time
  formats (`HH:MM`, `HHMM`, `H:MMam/pm`) via the extracted time parser;
  `set task-match-interval`/`set note-dedup-interval` for EOD progress-message
  throttling
- Note-to-note duplicate detection step in EOD Step 3c (Item #32 actual
  deliverable); existing task-to-entry matcher kept and runtime-fixed (#48) —
  re-scoped from `time_entries` to `notes`, self-match exclusion, cancellable
  via background thread + `threading.Event`, no time budget by design
- `workmain reports corrections [--date DATE]` listing command (PC-3 complete,
  Item #56)
- `tests/test_time_parser.py`, `tests/test_schedule_service.py`,
  `tests/test_meetings_repository.py`, `tests/test_delivery.py`,
  `tests/test_clockify.py` (106 tests added across Gates 1-7; 671 → 777)

### Changed

- All daemon job registration consolidated into `register_all_jobs(daemon)` —
  `build_scheduler()` is now pure scheduler construction; closes the
  Phase-10/Phase-13 registration split and the daemon-handle provenance gap
  that left slack/both delivery silently non-functional for five of eight
  scheduled triggers
- Single consolidated start-of-day notification (`job_workday_start`); wired
  to full content (meetings, carry-forward tasks, unresolved observation
  count) via `build_morning_briefing()`
- `SlackEodSession.save()`/`load()` round-trip `paused`, `pending_action`,
  `skip_targets`
- `CONTROL_RESUME` retries the current step rather than skipping it
- `handle_reply()` guards `CONTROL_SKIP`/`CONTROL_CONFIRM`/`CONTROL_RESUME`
  against mutating session state while a long-running step is still in
  flight; `CONTROL_STOP` remains unaffected
- Clockify staging write failure now exits non-zero (`click.ClickException`)

### Fixed

- `parse_note_duplicate()` corrected to mirror `parse_task_match()` literally
  — was non-functional as originally drafted (silently returned safe
  defaults on every call)
- `SlackEodSession.started_at` reverted to naive `datetime` — a
  timezone-aware default would have crashed session resume on daemon restart
- Task-match self-match exclusion — a same-day carry-forward note's own task
  no longer sees itself in its candidate list (was previously a trivial
  1.0-score self-match)

### Removed

- `config/non_working_days.json` — confirmed empty, migrated conceptually
  into `schedule_exceptions`, retired
- `delivery.py` `terminal`/`os`/`email` methods — retired (`terminal` was
  always journald logging under systemd, never a real fallback channel)

## [1.23.1] - 2026-06-25

### Changed

- `docs/SLACK_SETUP.md` v2.0 — rewritten for Socket Mode: polling setup removed
  (`im:history` scope, `slack_poll_state.json`, poll log references); Socket Mode
  setup added (App-Level Token generation, Socket Mode enable, Event Subscriptions
  `message.im`, Interactivity & Shortcuts enable); scope reference table updated
  (`connections:write` added, `im:history` removed); config/state files table
  updated (`eod_session.json` added, poll state removed)

## [1.23.0] - 2026-06-25

### Added

- `WorkmAInDaemon` class — absorbs `SlackMessageDispatcher`; owns `_socket_client`,
  `_eod_manager`, `_dm_channel`; proactive DM channel resolution at startup via
  `conversations.open()`; `main()` is now `daemon.start()`
- `WorkmAInSocketClient` — Socket Mode via persistent WebSocket; ack-within-3s then
  background-thread dispatch; in-memory `event_ts` deduplication (60-second eviction window)
- `SLACK_SOCKET_TOKEN` (`xapp-`) env var required; added to `.env.example`
- Block Kit Approve/Reject buttons for all action-executor confirmations
  (`wm_approve` / `wm_reject`); `ConfirmationGate.format_blocks()` added;
  `format_prompt()` retained as `fallback_text`
- T2 meeting-start and T3 meeting-end `DateTrigger` notifications per meeting;
  15-minute rescan job picks up impromptu meetings added during the day;
  cancelled meetings (`is_cancelled`) filtered
- T4 random check-in: `DateTrigger` at `random(30–120)` minutes after last
  notification; resets on every T2/T3/T4 notification; suppressed on weekends,
  `non_working_days.json` dates, outside 09:00–18:00, and during active T5 session;
  no DB query — purely notification-timing-based
- T6 inline correction re-presentation: `_maybe_post_correction_summary()` wired on
  all three execution paths (Block Kit button, typed confirm, T5 EOD manager); posts
  updated report status and `correction_note` after `correct_report` /
  `write_correction_note` actions
- T5 session persistence: `SlackEodSession.save/load/clear()` write to
  `~/.workmain/daemon/eod_session.json` (chmod 600); 24-hour staleness eviction;
  daemon-restart resume offer posted 5 seconds after socket connects
- `config/non_working_days.json` — user-maintained ISO-date holiday/time-off list;
  T4 suppression reads this file at scheduling time
- `tests/test_orchestration.py` — 45 tests (daemon dispatch, Block Kit gate,
  T2/T3 triggers, T4 suppression/scheduling, T6 correction paths, T5 persistence)

### Changed

- `daemon.py` startup: `socket_client.start()` before `scheduler_start()` (blocking)
- `client.py`: `fetch_messages()` removed (superseded by Socket Mode);
  `get_dm_channel()` retained; `post_blocks()` added
- `auth.py`: `get_socket_token()` added
- `scheduler.py`: APScheduler poll job removed; all trigger functions accept
  `daemon` reference; `scheduler_start()` / `scheduler_stop()` added

### Removed

- `workmain/integrations/slack/poller.py` — deleted; Socket Mode supersedes polling
- `tests/test_slack_poller.py` — deleted (16 tests); superseded by
  `tests/test_orchestration.py`
- APScheduler 10-second Slack poll job
- `~/.workmain/daemon/slack_poll_state.json` — no longer written
- Item 21 (Cloudflare Tunnel / Slack Events API) — Socket Mode delivers push events
  without a tunnel; item closed

## [1.22.4] - 2026-06-24

### Fixed

- `action_executor._execute_confirm_report`: now sets `updated_at`
  explicitly and returns early (no-op) if report is already confirmed
  or corrected. Matches CLI and eod_workflow behaviour.
- `action_executor._execute_correct_report`: correction description is
  now written to `correction_note` (Phase 12 Decision 21 design intent)
  rather than `corrected_content`. `corrected_content` is no longer
  overwritten by Slack corrections and remains reserved for full edited
  report text from $EDITOR. `status` is set to 'corrected' to prevent
  EOD regeneration.
- `_execute_correct_report` now returns `error="missing_correction"` if
  the correction field is absent or empty, rather than writing an empty
  string to `correction_note`.
- Fixed missing `datetime` import in `action_executor.py` — `datetime.now()`
  would raise `NameError` at runtime when either handler was invoked.

## [1.22.3] - 2026-06-24

### Fixed

- **Ollama keep_alive — eod step 3c freeze** — `/api/generate` payload now includes
  `keep_alive: -1`, keeping the model resident in VRAM between EOD runs. Without this,
  the 5-minute default eviction caused cold-start loads that exceeded the 120s request
  timeout, making step 3c hang for 120 seconds per carry-forward task before falling back
  to keyword scoring. Supplements the `OLLAMA_KEEP_ALIVE=-1` systemd environment variable
  applied on the Ollama LXC host. (`workmain/ai/providers/ollama.py` v1.3)

- **Ollama timeout hardened** — reduced from 120 → 30 seconds in both `config/ai_settings.json`
  and the `OllamaProvider` fallback default. A loaded model generating 64 tokens completes
  in well under 30 seconds; a tighter timeout allows step 3c's keyword fallback to engage
  sooner if Ollama is genuinely unresponsive.

- **`__version__` variable corrected** — `workmain/__version__.py` `__version__` variable
  was stale at `"1.22.1"` despite the v1.22.2 history entry and header; corrected to `"1.22.3"`.

## [1.22.2] - 2026-06-23

### Fixed

- **Item 33 — `reports show` correction_note display** — `reports show <id>` now
  renders a `Correction note:` line below the content panel when `correction_note`
  is non-empty on the report record. Previously the field was written to DB by the
  EOD workflow and Slack action executor but never surfaced in the CLI.
  (`workmain/cli/commands/reports.py` v2.12)

- **Item 34 — `build_weekly_prompt()` three defects** — corrects three AC failures
  from Phase 13 Sprint 2:
  (1) `corrected_content` is now preferred over `content` when set on a confirmed
  daily report, so user-edited corrections flow into the weekly prompt correctly.
  (2) When all 5 Mon–Fri weekdays have a confirmed or corrected daily report, the
  raw DB data query is now **skipped entirely** — the user prompt is built solely
  from confirmed summaries (token reduction). Previously confirmed summaries were
  prepended *on top of* raw data, increasing token count.
  (3) The fallback to raw data now triggers whenever **any** weekday lacks a confirmed
  daily (previously only fell back when zero confirmed dailies existed).
  (`workmain/ai/prompt_builder.py` v2.2)

## [1.22.1] - 2026-06-22

### Fixed

- **Intent parse config consolidation** — removed redundant `config_version`,
  `config_updated`, and `model_built` fields from `intent_parse_prompt.json`
  `_doc` block; stale copy (`"1.5"` vs correct `1.6`) caused significant
  confusion during the Intent Action Service Layer sprint. Replaced with a
  single `version_authority` pointer to `intent_parse_system_prompt.txt`.
- **`intent_parse_system_prompt.txt`** — added `VERSION AUTHORITY` comment
  block explicitly declaring this file as the single source of truth for
  version metadata.
- **`CLAUDE.md`** — new "Intent Parser Config — Source of Truth" section
  documents file ownership boundaries and the correct 6-step version bump
  workflow so future sessions don't re-derive the wrong answer.

## [1.22.0] - 2026-06-12

### Added

- **`workmain/services/` package** — new shared application service layer.
  `notes_service.create_note()` and `time_entry_service.create_time_entry()`
  encapsulate note and time entry creation for both the CLI and Slack
  `action_executor`, following the same pattern as `eod_workflow.py`.
- **`workmain/services/exceptions.py`** — typed service exceptions:
  `ServiceValidationError` (base), `MissingStartTimeError`,
  `InvalidTagsError` (carries `invalid_tags` + `valid_tags`).
- **`TagSystem.validate_full_names()` / `get_valid_full_names()`** — new
  instance methods on `TagSystem`; `get_valid_full_names()` module-level
  convenience wrapper added to `tag_utils.py`.
- **Migration 022** (`022_intent_action_constraints.sql`):
  `time_entries.entry_time` column now `NOT NULL`; `notes.tags` CHECK
  constraint restricts to the 6 full-name vocabulary values from
  `config/tags.json`.
- 34 new tests: `tests/test_notes_service.py` (13), `tests/test_time_entry_service.py` (17),
  plus 4 new tests in `tests/test_action_executor.py`
  (client_id stamping, invalid_tags error path, no-row guard). Suite: 624 passed.

### Fixed

- **Slack → DB `client_id` attribution**: `create_note` and `create_time_entry`
  actions arriving via Slack now stamp `client_id` from active-client state.
  Previously all Slack-originated entries were unattributed (`client_id = NULL`).
- **Null-timestamp time entries from Slack**: `create_time_entry` via Slack with
  no stated `start_time` now returns `error="needs_clarification"` and writes no
  row. Previously it wrote a `NULL` `entry_time` row, which violated the
  `entry_time NOT NULL` constraint added by migration 022.
- **`action_executor` `start_time` parsing** replaced with
  `TimeEntriesRepository.parse_time()` — supports `HH:MM`, `HHMM`, and AM/PM
  formats (supersedes the ad-hoc parser that only handled `HH:MM` and `HHMM`).

### Changed

- `notes add` CLI delegates note creation to `notes_service.create_note()` —
  behavior unchanged from the user's perspective.
- `time add` CLI non-meeting path delegates to
  `time_entry_service.create_time_entry()` — behavior unchanged. Meeting path
  (`--meeting`) is unchanged (meeting_id linkage deferred to Part 2/3).
- `action_executor._execute_create_note` and `_execute_create_time_entry`
  refactored to thin adapters over the new service layer.

## [1.21.0] - 2026-06-12

### Added

- **eod_workflow.py** — surface-agnostic EOD service layer extracted from
  `cli/commands/eod.py`. `EodStepResult` / `EodStepStatus` dataclasses;
  `get_step_sequence()` / `run_step()` public API; all 9–11 step runners
  in one module. CLI and daemon now share the same execution path.
- **SlackPoller** (`workmain/integrations/slack/poller.py`) — inbound DM
  polling via `conversations.history`. 10-second APScheduler interval;
  last-seen timestamp deduplication; channel_id stamped onto every dispatched
  message; state persisted to `~/.workmain/daemon/slack_poll_state.json`
  (chmod 600). First-run establishes baseline without replaying history.
- **ActionExecutor** (`workmain/orchestration/action_executor.py`) — executes
  confirmed action dicts against the database via existing repositories.
  Action types: `create_time_entry`, `create_note`, `update_task`,
  `defer_task`, `confirm_report`, `correct_report`, `deduplicate_task`,
  `write_correction_note`. `start_time` accepts `HH:MM` or `HHMM` format.
- **ConfirmationGate** (`workmain/orchestration/confirmation_gate.py`) —
  plain-text confirmation prompts for all action types; `is_confirmation()` /
  `is_rejection()` classifiers; 120-char description truncation.
- **T1 Morning Briefing** — 05:30 Mon-Fri APScheduler trigger sends today's
  meetings, active task count, and unresolved observation count to Slack DM.
- **T5 EOD Conversational Review** (`workmain/integrations/slack/slack_eod.py`)
  — message-driven state machine replaces interactive CLI prompts in daemon
  context. `start eod`, `continue`, `stop` keywords drive a step-by-step
  approval flow in Slack DM.
- **Ollama warm-up ping** on daemon startup (Item 38) — no-op generate
  request to pre-warm `workmain-intent` model; eliminates 55–72s cold-start
  penalty. Non-fatal if Ollama unavailable.
- Item 34 — weekly report prompt now uses `get_confirmed_dailies()` as context
  instead of re-querying 5 days of raw data; confirmed/corrected daily content
  is the source of truth for weekly aggregation.
- Item 33 — `write_correction_note` action type wires Slack DM corrections to
  `ReportsRepository.set_correction_note()`.
- Item 32 — `deduplicate_task` action type: duplicate task dismissed with
  `forwarding_note_id` pointing to canonical task.
- `tests/test_slack_poller.py` (16 tests) — polling, dedup, state, channel stamp
- `tests/test_action_executor.py` (36 tests) — action executor, confirmation gate

### Fixed

- Subprocess PATH in daemon context: all `eod_workflow.py` subprocess calls
  now use `_WORKMAIN_BIN` resolved via `Path(sys.executable).parent / 'workmain'`
  instead of bare `'workmain'` string — fixes `[Errno 2]` when daemon runs as
  systemd service without venv activated.
- Step 3 `DetachedInstanceError`: ORM lazy-load of `TimeEntry.note` moved
  inside session scope in `_run_review_step` non-interactive path.
- EOD session routing: `handle_reply` wrapped in try/except in
  `daemon.handle_message()`; exceptions no longer fall through to intent dispatch.
- Step runners return `FAILED` (not `COMPLETED`) on subprocess non-zero exit
  in daemon context — `_is_interactive()` guard on all 7 step runners.
- T1 Morning Briefing `DetachedInstanceError`: `build_morning_briefing()` and
  `_count_unresolved_observations()` moved inside session scope.
- `staging/` read-only in systemd service: `ReadWritePaths` in
  `deploy/workmain-notify.service` now includes `%h/Projects/workmain/staging`
  (`ProtectHome=read-only` previously blocked all writes to `staging/`).
- `conversations.history` omits `channel` field: `SlackPoller` stamps
  `msg['channel'] = channel_id` before dispatching to handler.

### Test suite

590 passed (538 baseline + 52 new: 16 poller + 36 action_executor)

## [1.20.1] - 2026-06-10

### Fixed

- Clockify sync push: Phase 13 note-first refactor caused `sync.py` to pass
  `entry.note.tags` (e.g. `['internal-only']`) as Clockify `tagIds`. Clockify
  rejected every push with `400 "Tag doesn't belong to Workspace"`. WorkmAIn
  tags are internal report-classification labels with no Clockify UUID
  equivalent; removed the `tags` argument from `create_time_entry()`.

## [1.20.0] - 2026-06-10

### Added

- `time_entries.note_id` — non-nullable FK to `notes.id` (ON DELETE RESTRICT);
  every time entry now references the note it was created from. Notes are the
  single source of truth for content, tags, and visibility.
- `TimeEntriesRepository.get_by_note_id()` — returns linked time entries by note
- Client/project consistency guard in `NotesRepository.create()`, `.update()`,
  `TimeEntriesRepository.create()`, `.update()` — raises `ValueError` on mismatch
- `notes delete` pre-check — user-friendly message when linked time entries exist;
  aborts before ON DELETE RESTRICT fires
- `clockify sync pull` auto-creates a note per imported entry (`source='clockify'`,
  `tags=['internal-only']`); post-pull review list for user re-tagging
- `preview_report()` gains `filter_client` + `client_id` — preview now applies
  identical filtering as `reports save`
- Migration 019: `projects.client_id` FK constraint (ON DELETE SET NULL)
- Migration 021: `time_entries.note_id` FK (non-nullable after backfill)

### Changed

- `time add`: creates note first, then time entry referencing it via `note_id`
- `time edit`: description edits route to `notes.content` via `note_id`
- EOD meeting condensation: note created first, then time entry with `note_id`
- `prompt_builder.py`: time entry content and tag filtering via `note_id` join;
  `internal-only` time entries excluded from client reports at DB level
- `NotesRepository.update()`: gains `client_id` parameter
- `TimeEntriesRepository.create()`: gains `clockify_id` + `synced_at`; drops
  `description` + `tags`
- `Project` model: `client_id` now has FK constraint + `client` relationship
- `Client` model: gains `projects` back-relationship
- `CLAUDE.md`: `created_date`/`entry_date` asymmetry documented

### Removed

- `time_entries.description` — denormalized copy of `notes.content`; dropped
- `time_entries.tags` — dead column (all rows `[]`); dropped
- `report_recipients.email` — dead denormalized column; dropped (migration 020)
- `ReportRecipient.email` field and `__repr__` reference
- `email_repository.py` `email=recipient.email` write

### Fixed

- `clockify sync pull`: `TypeError: create() got unexpected keyword argument
  'clockify_id'` resolved; signature aligned; `synced_at` atomic at create
- `prompt_builder.py`: time entry tag filtering now structural (DB join),
  not AI instruction only — resolves Issues A and B from hotfix v1.19.1/v1.19.2
  permanently
- `preview_report()`: client filter now applied — preview matches `reports save`

## [1.19.2] - 2026-06-05

### Fixed

- `workmain/ai/prompt_builder.py` v1.9 — `_get_section_data` now respects the
  `data_sources` field declared in each template section. Time entries and meetings
  are only fetched when explicitly listed (e.g., weekly_client sections 2–5 declare
  `["notes"]` only). Previously the v1.6 hotfix made ALL sources always fetched
  regardless, causing untagged Clockify time entry descriptions to appear in timeline,
  risks, and artifacts sections of the client report. For client-type reports
  (`filter_client=True`), the Work Entries block header now carries an explicit
  context-only instruction directing the AI to anchor on tagged notes rather than
  deriving report content from time entry descriptions.

## [1.19.1] - 2026-06-05

### Fixed

- `workmain/ai/prompt_builder.py` v1.8 — `ai_instruction` per section now included in
  the user prompt before each section's data block. The field was defined in every
  template section (daily, weekly, monthly) but never read by the prompt builder.
  Without it the AI had no per-section guidance and incorporated internal time entry
  descriptions into the weekly client report regardless of note tag filtering. Fix is
  one targeted insertion in `_build_user_prompt()`.

## [1.19.0] - 2026-06-05

### Added

- `workmain/ai/providers/ollama.py` v1.2 — OllamaProvider fully implemented:
  `generate()` (POST /api/generate, stream=false; only `num_predict` sent per-request —
  Modelfile owns temperature/top_p/top_k/repeat_penalty), `check_availability()`
  (GET /api/tags, model prefix matching), `_build_prompt()` (Mistral [INST] format);
  timeout default 120s for cold-start headroom
- `workmain/ai/intent_parser.py` v1.1 — IntentParser: natural language Slack DM input →
  structured JSON action dict via workmain-intent:latest; system_prompt=None at runtime
  (Modelfile owns system); txt file loaded for fail-fast validation only; markdown fence
  stripping; IntentParseError on non-JSON output; ai_costs tracking for intent_parse
- `config/intent_parse_prompt.json` v1.1 — generation parameters + `_doc` metadata block;
  `system_prompt_file` reference; `generation_options` (temperature: 0.4, top_p, top_k,
  repeat_penalty) listed as Modelfile reference — not sent per-request
- `config/intent_parse_system_prompt.txt` — human-readable system prompt with versioning
  header and tuning workflow; 7 action types with examples and inference rules; source of
  truth for Modelfile SYSTEM block (sync to IaC before rebuilding model)
- `workmain/ai/base_provider.py` v1.2 — `GenerationRequest` gains
  `generation_options: Optional[Dict[str, Any]] = None`; Claude/Gemini providers ignore
  this field; OllamaProvider merges it into options dict when set
- Migration 018 — extend `ai_costs` interaction_type CHECK to include `'intent_parse'`
- `scripts/migrate_018_extend_ai_costs.py` — Python migration runner for Migration 018
- `tests/test_ollama_provider.py` v1.0 — OllamaProvider unit tests (10 cases; all HTTP mocked)
- `tests/test_intent_parser.py` v1.0 — IntentParser unit tests (12 cases; all Ollama/DB mocked)

### Fixed

- `workmain/ai/note_condenser.py` v2.1 — replace broken `_format_writing_style_context`
  (queried three non-existent JSON keys, always returned empty header) with
  `StyleAdapter.get_style_prompt("internal")` for consistent AI voice across condensation
  and reports

### Removed

- `ProviderConfig` dataclass from `workmain/ai/base_provider.py` — dead code since
  v1.18.0; no remaining consumers (Item 36 closed)
- `ProviderConfig` removed from `workmain/ai/__init__.py` exports and `__all__`

### Database

- Migration 018: `ai_costs` CHECK constraint extended for `'intent_parse'`
- `workmain/database/models.py` v2.6: `AiCost` CHECK constraint updated to match schema

## [1.18.3] - 2026-06-04

### Fixed

- EOD Friday Step 7 (weekly report) now presents the same interactive review menu as
  the daily report step: pre-check skips regeneration if a confirmed/corrected weekly
  report already exists for the date; `--date` is passed to the subprocess for backdated
  EOD consistency; `[v]iew / [e]dit / [c]onfirm / [s]kip` menu with `$EDITOR` support
  and staging-file sync from `report_metadata['file_path']` after saving corrections.

## [1.18.2] - 2026-06-03

### Fixed

- EOD Step 4a edit and `reports correct`: corrected content was committed to the DB
  (`report.corrected_content`) but the staging file was never updated, so `email save`
  and Google Docs upload used the original AI-generated content instead of user edits.
  Fix: after `session.commit()`, overwrite `staging/reports/<report>.md` from
  `report.report_metadata['file_path']` in both `eod.py` and `reports.py`.

## [1.18.1] - 2026-06-03

### Fixed

- Note condensation truncation with Gemini primary provider — raised `max_tokens` from
  200 → 1024 in `note_condenser.py`; `gemini-2.5-flash` uses thinking tokens from the
  `max_output_tokens` budget, leaving insufficient space for the visible summary and
  producing mid-phrase cutoffs (e.g. `"Splunk Normalization Sync: Reviewed app"`)

## [1.18.0] - 2026-06-03

### Added

- `workmain/ai/providers/` subpackage — `PROVIDER_REGISTRY` as single registration
  point; adding a provider = one file + one registry entry + one config section
- `workmain/ai/providers/claude.py` — `ClaudeProvider` v2.0, config-driven model
- `workmain/ai/providers/gemini.py` — `GeminiProvider` v2.0, config-driven model
- `workmain/ai/providers/ollama.py` — `OllamaProvider` v1.0, ABC-compliant Phase
  13-1 stub; all 5 abstract methods present; `generate()` raises
  `ProviderUnavailableError`; activation checklist in docstring
- `ProviderUnavailableError(ProviderError)` — new exception for disabled/
  unregistered providers; distinct from connectivity failures
- `ProviderType.OLLAMA = 'ollama'` added to enum
- `BaseProvider.test_connection()` — default method wrapping `check_availability()`
- `workmain/ai/provider_manager.py`: `get_provider(name)`,
  `get_all_provider_configs()`, `get_registered_provider_names()`, `is_disabled()`
- `providers set default REPORT_TYPE PROVIDER` — read-modify-write implementation
  (replaces NOT IMPLEMENTED stub); `--fallback/-f`; `--force`; updates `last_updated`
- `providers config show` — new subcommand; Providers panel + Report Type
  Assignments panel; `api_key_env` shown, never the key value
- `docs/ai_settings_guide.md` — annotated schema for `config/ai_settings.json`;
  how to change provider assignments; how to add a new provider; Phase 13-1 Ollama
  activation checklist (Item 10)
- `config/ai_settings.json`: `ollama` section (enabled: false); `cost_structure`
  field in all provider sections
- `tests/test_provider_foundation.py` — 36 new tests (registry, base_provider
  additions, OllamaProvider stub, config-driven model, ProviderManager N-provider,
  dynamic CLI validation, providers set default read-modify-write)

### Changed

- `BaseProvider.__init__` now accepts `dict` (was `ProviderConfig`); each provider
  reads its own fields via `config.get()`
- `ProviderManager._load_config()` now instantiates providers from `PROVIDER_REGISTRY`
  (was a `ReportTypeConfig`-only setup); `_providers` dict is now string-keyed
- `ProviderManager.generate()` uses `get_provider(primary.value)` — string-keyed
  lookup (was enum-keyed via `_get_provider()`)
- `providers test <provider>` — `click.Choice` removed; dynamic validation against
  registry; disabled providers show informational message instead of crashing
- `providers costs --provider` — `click.Choice` removed; same runtime validation
- `providers list` — N-provider-safe dynamic loop; `cost_structure` column from
  config; disabled status without connectivity check
- `"Sending to Claude..."` made dynamic in `meetings.py` and `notes.py` — reads
  active provider from `note_condensation` config (Category B display accuracy fix)
- `workmain/ai/__init__.py` — `get_claude_client`/`get_gemini_client` exports
  removed; `providers/` subpackage re-exports added; `ProviderUnavailableError`
  exported
- `test_ai_clients.py`, `test_ai_foundation.py` — updated for new provider API

### Removed

- `workmain/ai/claude_client.py` — replaced by `providers/claude.py`
- `workmain/ai/gemini_client.py` — replaced by `providers/gemini.py`
- `ProviderManager.register_provider()` — providers now instantiated from registry
- `ProviderManager._get_provider()` — replaced by `get_provider(name: str)`
- `ProviderManager.check_provider_status()` / `get_all_provider_statuses()` — dead
  code removed

### Closed

- Item 10 — Streamlined Model Update Process: `docs/ai_settings_guide.md` documents
  the config-driven model update mechanism
- Item 11 — Add New AI Provider: N-provider extensible registry; Ollama stub in place
- Item 35 — AI Model Config-Driven Selection: `ClaudeProvider` and `GeminiProvider`
  read `model` from `ai_settings.json`; model updates are config-only

## [1.17.0] - 2026-05-29

### Added

- `ai_costs` table — persists every AI API interaction (reports + condensations)
  with provider, model, token counts, cost, generation time, and FK links to
  reports/meetings; migration `017_ai_costs.sql`; backfill script populates
  102 historical report rows from `report_metadata`
- `AiCostRepository` — `create()`, `get_filtered()`, `get_summary(provider=)`;
  sentinel-date-safe aggregate queries via `_date_start_bound`/`_date_end_bound`
- `workmain/utils/date_utils.py` — `resolve_date_window()` and
  `format_date_window_label()` shared by all four costs commands
- `workmain notes costs` — condensation costs from `ai_costs`; full date filter
  set (`--date/-d`, `--start/-b`, `--end/-e`, `--month/-M`, `--all`) + `--provider/-P`
- `workmain meetings costs` — same scope, per-meeting context_label detail
- 30 new tests (`test_ai_costs.py`); suite: 443 passed

### Changed

- `workmain providers costs` — redesigned as aggregate view from `ai_costs` table;
  totals by provider and interaction type; full date filter set; defaults to
  current month
- `workmain reports costs` — redesigned as per-report detail view from
  `report_metadata`; `--type/-R`, `--provider/-P`, `--limit/-n` + full date
  filter set; defaults to current month
- `ProviderManager._load_config()` — fully implemented (was a stub since Phase 4);
  reads `config/ai_settings.json` on every instantiation; fixes Claude being
  hardcoded regardless of config
- `note_condenser.py` — generation routed through `provider_manager` using
  `note_condensation` config entry; persists `ai_costs` row after condensation
- `report_generator.py` — template-metadata provider override block removed;
  config-driven selection via `provider_manager` now respected end-to-end

### Fixed

- All `datetime.utcnow()` calls replaced with `datetime.now(timezone.utc)`
  (`models.py` GDriveUpload default, `gdrive_repository.py`) — Item 13 complete

## [1.16.1] - 2026-05-28

### Fixed

- `workmain tasks list` now always shows the ID column — previously hidden behind
  `--show-ids` flag, making `tasks complete <id>` impractical to use
- `workmain tasks list` Tags column now displays short-form aliases (e.g. `cf ilo`)
  instead of appearing empty — root cause was Rich markup stripping the `[tag-name]`
  bracket format produced by `note.display_tags`; fixed via new `format_tags_short()`
  helper in `tag_utils.py` using `TagSystem.reverse_mappings`
- Same tags fix applied to `workmain tasks today` output

## [1.16.0] - 2026-05-28

### Added

- `task_status` table — lifecycle tracking for carry-forward notes
  (active | completed | dismissed); backfill migration creates active
  records for all existing carry-forward notes
- `workmain tasks list` — filterable by --status, --search, --limit,
  --show-ids; replaces tasks carryover as primary tasks interface
- `workmain tasks today` — active tasks created today
- `workmain tasks show IDENTIFIER` — full detail view for a single task
- `workmain tasks complete IDENTIFIER` — mark task complete
- `workmain tasks dismiss IDENTIFIER` — mark task dismissed (done by
  others or no longer relevant)
- `workmain reports confirm IDENTIFIER` — attest report accuracy
- `workmain reports correct IDENTIFIER` — open editor to correct report;
  original preserved in content field; correction stored in
  corrected_content
- `--status` filter added to `workmain reports list`
- EOD Step 3c — carry-forward task matching against today's time entries;
  keyword scoring surfaces completion candidates for user review
- EOD Step 3b — flagged items now display full observation text (not
  just count)

### Changed

- EOD Step 4a now presents an interactive review menu (view/edit/confirm/
  skip) immediately after daily report generation — same UX as the weekly
  report. Edit opens `$EDITOR`; on save status is set to `corrected`.
  Confirm without editing sets status to `confirmed`. Skip leaves report
  `unconfirmed`. Pre-check skips generation if a confirmed/corrected
  report already exists for the target date.
- Reports generated by EOD now start as status='unconfirmed'; weekly
  aggregation only pulls confirmed or corrected daily reports
- `notes add` and `notes edit` now create/update task_status records
  when carry-forward tag is added or removed

### Deprecated

- `workmain tasks carryover` — use `workmain tasks list` instead;
  deprecated alias remains functional with warning; full retirement
  Phase 15

### Database

- Migration 015: task_status table with backfill
- Migration 016: reports status, corrected_content, correction_note
  columns; existing reports grandfathered as confirmed

### Documentation

- CLI_STANDARDS.md v2.4: carryover entry marked deprecated; --status
  added to §5.3; V6 and V7 resolved

## [1.15.0] - 2026-05-26

### Added

- `workmain notes list` — unified filter command: `--date/-d`, `--meeting/-m`,
  `--search/-s`, `--tags/-t`, `--limit/-n`, `--history/-H`, `--show-ids`; default
  7-day window when no filter is provided; date range disabled when `--meeting` or
  `--search` is active so all-time history is searchable
- `workmain notes show <id-or-keyword>` — single record detail view with full field
  display (content, tags, created, meeting, project, source)
- `--search/-s` option on `workmain notes today` — Python-level substring filter
  applied after the daily fetch
- `get_filtered()` method on `NotesRepository` — combined AND filter supporting
  date_filter, date range, meeting_ids, FTS search, tag OR logic, and limit

### Changed

- `workmain meetings template use` — flags renamed: `--start-date/-d` → `--start/-b`
  and `--until/-u` → `--end/-e` (compliant with §5.3 reserved table)
- `workmain meetings rename` — `NEW_TITLE` positional argument converted to
  `--title/-l` named option; hard break (no deprecation alias); Click surfaces an
  explicit error for old positional usage

### Removed

- `workmain meetings create --attendees/-a` — CLI option removed; `Meeting.attendees`
  model field and `meetings_repo.create()` parameter preserved intact for Phase 14+

### Deprecated

- `workmain notes date` — delegates to `notes list --date` with yellow warning
- `workmain notes search` — delegates to `notes list --search` with yellow warning
- `workmain notes meeting` — delegates to `notes list --meeting` with yellow warning

### Standards

- `CLI_STANDARDS.md` bumped to v2.3 — §3.3 approved verbs: `log`, `complete`,
  `dismiss`, `confirm`, `correct` added; `carryover` retirement note updated to
  Phase 12; §5.3 `-H/--history` scope updated from `notes meeting only` to
  `notes list (when --meeting provided)`; violation register: M1/M2/M3 added and
  resolved; V6 target updated Phase 11 → Phase 12

### Tests

- 31 new tests: `test_notes_list.py` (24) + `test_notes_show.py` (7)
- Suite: 339 passed, 0 failed

## [1.14.0] - 2026-05-22

### Added

- `workmain slack set channel <channel>` — set Slack channel for the active client;
  normalizes channel name (adds `#` if absent)
- `workmain slack set workspace` — informational command showing current workspace name
  and config file path for manual editing
- `clients.slack_channel` — per-client Slack channel column (nullable TEXT)
- `report_recipients.client_id` FK wired — previously a bare stub column; now has a
  foreign key to `clients(id)` with `ON DELETE SET NULL` and an index
- `EmailRepository.list_for_client()` — merges global (client_id IS NULL) and
  client-scoped recipients for email draft generation; no-op client_id returns global only

### Changed

- `slack post` — reads `clients.slack_channel` for active client first; falls back to
  `config.json` default_channel; channel resolution uses a dedicated mini-session
- `email assign` / `email unassign` — ambient active client context drives recipient
  scoping; no explicit flag required; output shows `[global]` or `[client: Name]` scope
- `email save` — uses `list_for_client()` for recipient resolution; global + active
  client-scoped recipients merged; deduplication: client-scoped role wins over global
- `slack status` — shows `Channel: #x (Client: Y)` with per-client resolution
- `config.json` — `default_channel` key migrated to active client's `slack_channel`;
  file now contains `workspace_name` only

### Removed

- `workmain slack channel set` — retired; replaced by `workmain slack set channel`
  (different backing store, different semantics — not an alias)

### Standards

- `CLI_STANDARDS.md` bumped to v2.2 — §2.4 `set` subgroup carve-out documented;
  V23 updated to resolved; V24 added (`slack channel set` retirement)

## [1.13.0] - 2026-05-12

### Added

- **`workmain clients` CLI group** — full CRUD for client records: `clients add <name>`,
  `clients list`, `clients show <name-or-id>`, `clients delete <name> [--force]`,
  `clients set active <name>`, `clients status`. `set active internal` clears the active
  context. The name `internal` (any case) is reserved and cannot be used as a client name.
- **`system_state` table** — generic key-value store (`TEXT` key, `TEXT` value,
  `updated_at TIMESTAMPTZ`). Replaces `notification_config` for all settings that were
  previously stored there. New `SystemStateRepository` with typed helpers: `get_bool()`,
  `set_bool()`, `get_int()`.
- **`clients` table** — stores client records with `is_active` flag and a CHECK constraint
  preventing `lower(name) = 'internal'`. New `ClientRepository` with atomic `set_active()`
  that updates both `clients.is_active` and `system_state.active_client_id` in one
  transaction, guaranteeing exactly one active client at all times.
- **`client_id` FK on all data tables** — nullable `client_id` (ON DELETE SET NULL) added
  to `notes`, `meetings`, `time_entries`, and `reports`. All data-creation commands now read
  `active_client_id` from `system_state` and stamp it onto every new record.
- **`get_client_filter()` in `reports.py`** — reads `recipient_type` from the active
  template JSON (`client` → filter by active client_id; `internal_management` → no filter)
  and returns `(filter_client, client_id_filter)` for the report generator.
- **43 new tests** — `test_system_state_repository.py` (11), `test_client_repository.py`
  (15), `test_clients_commands.py` (17). Suite: 282 passed.

### Changed

- **`NotificationConfigRepository` replaced by `SystemStateRepository`** — all Phase 10
  notification settings previously stored in `notification_config` are now stored in
  `system_state`. `NotificationConfigRepository` removed; callers migrated to
  `SystemStateRepository`.
- **Data-creation commands stamp active client** — `notes add`, `notes log`,
  `meetings create`, `time add`, `reports save`, and `slack post` each read
  `active_client_id` from `system_state` at call time and pass `client_id` to the
  underlying repository `create()` call.
- **`prompt_builder.py` supports client filtering** — `build_prompt()` accepts
  `filter_client` and `client_id` params; private fetch methods call
  `get_for_date_client()` variants on notes, time, and meetings repositories so reports
  only include the active client's data when `recipient_type = 'client'`.
- **`eod.py` weekly step skips without active client** — `_run_weekly_report_step()`
  checks `system_state.active_client_id` before spawning the weekly report subprocess;
  skips gracefully (non-fatal) if no client is set.
- **`interface.py` updated for Phase 11** — `status()` shows `Active Client` line and
  `Clients Configured` count; `today()` includes a CLIENT CONTEXT section with four
  command hints.

### Removed

- **`notification_config` table** — superseded by `system_state`. Migration
  `010_add_system_state.sql` creates `system_state`; `011_add_clients.sql` creates
  `clients`; `012_add_client_id_attribution.sql` adds `client_id` FKs and drops
  `notification_config`.

## [1.12.2] - 2026-05-11

### Fixed

- **Cancelled Outlook meetings now detected automatically** — when a recurring series (or
  individual occurrence) is cancelled in Outlook and removed from subsequent ICS exports
  without a `STATUS:CANCELLED` signal, the new reconciliation step in `calendar import`
  detects the absence. Any future meeting within the ICS date window that is no longer
  present is soft-cancelled (`is_cancelled = True`) and shown in the import preview as
  `(cancelled — no longer in Outlook)`.
- **`STATUS:CANCELLED` no longer hard-deletes** — previously, an explicit `STATUS:CANCELLED`
  event in the ICS would hard-delete the meeting row, orphaning any attached notes
  (`meeting_id` set to NULL). Both cancellation paths now use soft-cancel: the meeting
  row is preserved with `is_cancelled = True` and notes remain linked.
- **`meetings list` filters cancelled meetings** — cancelled meetings are excluded from
  default list output. Use `workmain meetings list --cancelled` for historical lookup.
  The `[CANCELLED]` badge appears when viewing a cancelled meeting via `meetings show`.

## [1.12.1] - 2026-05-08

### Fixed

- **Notification em dash encoding** — Windows does not default to UTF-8 (codepage 65001),
  causing em dash characters (`—`) in notification titles and AI-narrated body text to render
  as garbage in Windows toast notifications. All hardcoded scheduler job titles now use ` - `
  instead of `—`. A `_sanitize_for_windows()` helper in `delivery.py` also strips em/en dashes
  from the body at delivery time, covering AI-generated narration text.
- **Silent OS delivery failures** — `_deliver_os()` captured subprocess output but never logged
  it, so `wsl-notify-send.exe` failures were invisible in the systemd journal. Subprocess stdout
  and stderr are now logged at WARNING level. The resolved `NOTIFY_CMD` path is logged at INFO
  on each delivery for diagnostics.

## [1.12.0] - 2026-05-08

### Added

- **`meetings reschedule <id_or_title>`** — adjust a single recurring occurrence's date and/or
  time without affecting the rest of the series. Works on both ad-hoc and Outlook-managed
  recurring meetings. Sets `is_manually_modified=True` so ICS reimport will not overwrite
  the change. Prompts to update any linked time entry after rescheduling.
- **`meetings series edit <id_or_title>`** — bulk-update the wall-clock start/end time for all
  future occurrences in a recurring series from today (or `--from-date`) forward. Sets
  `is_manually_modified=True` on each updated row.
- **`meetings skip <id_or_title>`** — remove a single occurrence from a recurring series without
  touching other occurrences. Notes on the skipped occurrence are unlinked and preserved.
- **`meetings template add/list/delete/use`** — save recurring meeting creation patterns
  (title, frequency, time, duration window) to `config/meeting_templates.json` and use them
  to bulk-create meeting series in one command.
- **`Meeting.is_manually_modified` column** — new boolean on the meetings table (migration:
  `scripts/migrate_add_is_manually_modified.py`). Ground truth for ICS protection:
  Rule 1 — flagged rows are always skipped by ICS reimport (local change wins).
  Rule 2 — RECURRENCE-ID exceptions from Outlook applied to unflagged rows set the flag,
  protecting Outlook-pushed reschedules from being overwritten by future imports.

## [1.11.4] - 2026-05-06

### Fixed

- **Pre-meeting reminders never firing** — `job_workday_start` imported `_scheduler`
  from `daemon.py`, but when the daemon runs as `python -m workmain.daemon.daemon`,
  the module loads as `__main__` and the cross-module import resolved to a fresh instance
  where `_scheduler = None`. The `if _scheduler is not None:` guard silently skipped
  `_schedule_meeting_reminders` on every workday start. Fix: `_scheduler` is now owned
  by `scheduler.py` (the module that defines `build_scheduler()`), so `job_workday_start`
  accesses it directly with no cross-module import ambiguity.

### Added

- **`workmain notifications status` — Today's Schedule section** — shows all of today's
  remaining cron-based notifications (Workday Start, Daily Closeout, EOD Prompt, etc.)
  and any pre-meeting reminders with past/upcoming tags. Pre-meeting times are read from
  `~/.workmain/daemon/scheduled_jobs.json` which the daemon now writes after each
  `_schedule_meeting_reminders` call.

## [1.11.3] - 2026-05-06

### Fixed

- **`schedule holiday add`** — date was a positional argument; now `--date/-d` required option
  per `CLI_STANDARDS.md §5.3` reserved flag table
- **`schedule timeoff add`** — start/end dates were positional arguments; now `--start/-b` and
  `--end/-e` required options per §5.3
- **`schedule timeoff add --notes/-N`** — replaced with `--title/-l` consistent with
  `holiday add`; `-N` is scoped to `time add` only
- **`schedule holiday remove`, `schedule timeoff remove`** — renamed to `delete` per §3.2
  standard CRUD vocabulary (`remove` is a banned synonym)
- **`CLI_STANDARDS.md`** — §5.3 `-l/--title` scope expanded to include `schedule holiday add`
  and `schedule timeoff add`; Violation Register V19–V22 added and resolved

## [1.11.2] - 2026-05-05

### Fixed

- **Daemon startup ordering** — `_schedule_meeting_reminders()` and the "daemon running"
  log were placed after `scheduler.start()`, which is a blocking call. Pre-meeting
  reminders were never scheduled; both lines now execute before `scheduler.start()`.
- **AF_VSOCK missing from RestrictAddressFamilies** — WSL2 interop (needed to run
  `wsl-notify-send.exe`) uses `AF_VSOCK` sockets to communicate with the Windows NT
  kernel. Without it, every call returned `EAFNOSUPPORT` / exit code 1. Added
  `AF_VSOCK` to the allowed set in `workmain-notify.service`.
- **AssertUser=!root removed** from `workmain-notify.service` — directive is not
  recognized by the installed systemd version; produced warning spam. Root guard is
  enforced by `_check_not_root()` in `daemon.py`.

## [1.11.1] - 2026-05-05

### Fixed

- **wsl-notify-send invocation** — `delivery.py` was passing title and body as two
  positional args; `wsl-notify-send` v0.1 only accepts one positional arg (body) and
  uses `--category` for the notification title. Two positional args caused the binary
  to print usage and exit 0 without sending a toast. Terminal echo still appeared,
  masking the failure. Fixed by passing `--category <title> <body>`.

## [1.11.0] - 2026-05-05

### Added

- **Always-on background daemon** (APScheduler, systemd user service `workmain-notify`)
- **Rules-based inspection engine** — 5 deterministic pre-notification checks: time gap,
  coverage, tag anomaly, missing notes, carry-forward
- **AI narration layer** — enriched notification bodies via existing provider abstraction
  (Level 2; max 200 tokens; fallback to bullet list on provider failure)
- **`workmain schedule` command group** — holiday and time-off exception management
  (`schedule holiday add/list/remove`, `schedule timeoff add/list/remove`)
- **`workmain notifications` command group** — delivery method config and live status
  (`notifications set/test/status/enable/disable`)
- **Acknowledgment store** — addressed items suppressed from future inspection cycles;
  7-day TTL, SHA-256 keyed by observation type + data
- **EOD pre-flight inspection step** — inspection + narration integrated into
  `_build_step_sequence()` as step 3b; writes `last_inspection.json` state file
- **WSL notification support** — `wsl-notify-send` auto-detected via glob search;
  Rich terminal Panel fallback always available
- **DB migrations** — `007_schedule_exceptions.sql`, `008_notification_config.sql`
- **28 new tests** — `test_schedule_commands.py` (16), `test_notifications_commands.py` (12);
  `test_notification_engine.py` (15, added at Gate 3); total suite: 221 passed

### Security

- systemd unit: `NoNewPrivileges=yes`, `ProtectSystem=strict`, `ProtectHome=read-only`,
  `MemoryDenyWriteExecute=yes`, `RestrictAddressFamilies`, `SystemCallFilter=@system-service`,
  resource limits (`MemoryMax=256M`, `CPUQuota=20%`, `TasksMax=32`, `LimitNOFILE=256`)
- Python root guard in daemon startup (`os.getuid()` check, exits with message)
- All daemon paths derived from `WORKMAIN_STATE_DIR` env var for future portability
- WSL2 exceptions documented: `CapabilityBoundingSet=` and `LimitNPROC=64` omitted
  (kernel EPERM); security exposure score 4.3 (target < 5.0)

### Resolves

- CLI_STANDARDS.md V8 (add-holiday) and V9 (add-timeoff) — commands built correctly
  under `schedule` group from day one

### Deferred

- Trigger time configuration → Phase 14 (Setup Wizard)
- Email notification delivery → Phase 13
- Inbound Slack → Phase 13
- System service promotion → Feature Backlog Item 30

## [1.10.0] - 2026-05-01

### Added

- **Name-or-ID resolution on all resource-targeting commands (Item 26 / CLI V18)** —
  all `edit`, `delete`, and `rename` commands now accept either an integer ID or a
  name/title string as the `<identifier>` argument:
  - `workmain notes edit <identifier>` — digit → ID lookup; string → content substring match with fuzzy picker
  - `workmain notes delete <identifier>` — same
  - `workmain meetings edit <identifier>` — digit → ID lookup; string → fuzzy title match with picker
  - `workmain meetings delete <identifier>` — same
  - `workmain meetings rename <identifier> <new-title>` — same
  - `workmain meetings condense <identifier>` — replaces previous title-only inline picker
  - `workmain meetings merge <from-identifier> <to-identifier>` — both args accept ID or name
  - `workmain time edit <identifier>` — digit → ID lookup; string → description substring match
  - `workmain time delete <identifier>` — same
  - `workmain email recipients delete <identifier>` — digit → ID lookup; string → email/name match
- **Direction B fixes** — commands that previously accepted ONLY a name string now also
  accept a numeric ID: `notes add/edit/log --meeting/-m`, `notes meeting <identifier>`,
  `meetings condense <identifier>`, `meetings merge <from> <to>`
- **New repository methods:** `NotesRepository.find_by_content_like()`,
  `TimeEntriesRepository.find_by_description_like()`
- **17 new tests** in `tests/test_name_or_id_resolution.py` covering ID path, name path,
  ordering, limit, and missing-record behavior for all three repositories

## [1.9.7] - 2026-04-30

### Added

- **`workmain meetings list --date/-d YYYY-MM-DD`** — filter meeting list to a
  specific date. Useful for reviewing past-day meetings to assign notes after
  running a backdated EOD. Can be combined with `--search/-s` to further filter
  by title. Reuses existing `MeetingsRepository.get_by_date()`.

## [1.9.6] - 2026-04-30

### Fixed

- **`eod --date` gdocs step showed ✓ but didn't re-upload to Drive** — the
  `gdocs upload notes/report/clockify` commands guard against duplicate uploads and
  do an early `return` when a file is already recorded as uploaded. The EOD
  `_run_step` wrapper treated that early return as success and showed ✓ in the
  summary, even though nothing was uploaded. When running EOD for a past date (a
  redo by definition), the gdocs step now appends `--force` to the subprocess call
  so the corrected files actually reach Google Drive.

## [1.9.5] - 2026-04-30

### Fixed

- **Step 3 table label still said "Review today's time entries"** — the v1.9.4 hotfix
  updated the Click docstring and dry-run message but missed the hard-coded string
  inside `_build_step_sequence()`. Updated to "Review time entries".
- **Report generation ignored non-meeting work entries** — `prompt_builder.py`
  only included time entry descriptions when the template section type was
  `"time_tracking"` or `"summary"`. The daily_internal template sections
  (deliverables, accomplishments, etc.) never received time entry content, so the AI
  only saw meeting notes. Individual work entry descriptions (time, hours, description)
  are now included in every section's context. The project-level summary (total hours,
  by-project breakdown) remains gated to `time_tracking`/`summary` sections.

## [1.9.4] - 2026-04-30

### Fixed

- **`eod --date` review step showed wrong day's entries** — step 3 always called
  `workmain time today` regardless of the `--date` flag. It now calls
  `workmain time date <YYYY-MM-DD>` when running for a past date, so you see the
  correct day's time entries during the review loop.
- **`eod --date` report missed retroactively-added notes** — notes created via
  `workmain time add -d <past-date>` were stamped with today's `created_at`
  timestamp, so the report generator's date-range query (which filters by
  `Note.created_date`) couldn't find them. The note's `created_at` is now set to
  match `entry_date` when backdating, so the note lands on the correct date and
  appears in the generated report.
- **Stale "today's" language in `eod` help text** — the docstring and dry-run output
  referred to "today's time entries" even when `--date` was in use. Updated to
  "time entries" throughout. Added `-d` short-form example to the help text.

## [1.9.3] - 2026-04-15

### Fixed

- **`calendar import` RECURRENCE-ID exceptions ignored** — when Outlook exports a
  single rescheduled occurrence (e.g. Apr 17 moved to Apr 24), the ICS contains both
  the series master (RRULE) and a RECURRENCE-ID override VEVENT with the same UID.
  Previously the override was silently discarded by Pass 2 deduplication and the RRULE
  expansion generated the original date as if no move occurred. The override VEVENT is
  now routed to a separate exceptions map in Pass 1 and applied during RRULE expansion:
  the original occurrence is replaced by the exception's new DTSTART/DTEND with a
  deterministic synthetic UID `{series_uid}_{new_dtstart_YYYYMMDDTHHMMSS}`.
  Cancelled exceptions (STATUS:CANCELLED on the override VEVENT) drop the occurrence
  entirely. Re-import is idempotent — the same synthetic UID is produced each time.

### Added

- **Series Notes in meeting display** — recurring Outlook meetings now show a
  "Series Notes: N total" line when prior occurrences of the same series hold notes
  beyond the current occurrence. Only shown when the series total exceeds the current
  occurrence count (no duplicate display when all notes are on the current occurrence).
  Applies to `meetings today`, `meetings list`, `meetings show`, and anywhere
  `format_meeting_display()` is used. Non-recurring and ad-hoc meetings are unaffected.

## [1.9.2] - 2026-04-15

### Fixed

- **`calendar import` missing SUMMARY** — ICS import no longer raises `ICSParseError` on
  recurrence exception VEVENTs that omit the SUMMARY field. RFC 5545 §3.6.1 defines SUMMARY
  as optional; Outlook legally omits it when an override changes only the time, not the title.
  Missing titles are now resolved via UID-based inheritance from the series master event.
  Any event with no resolvable title falls back to `"(No Title)"`.

## [1.9.1] - 2026-04-10

### Fixed

- **`notes search` meeting display** — recurring meeting instances are now distinguishable
  in note search output; meeting line now shows `Meeting Name (ID: ###)` instead of
  title only. Preparatory work for Phase 12 §4.3 ID-or-name input standardization.

## [1.9.0] - 2026-04-06

### Changed — Breaking CLI Changes (CLI Standardization Sprint Part 2)

- **`templates list-aliases` removed** — alias names are now shown inline in `workmain templates list` output
- **`templates section add <template> <title>`** — was `templates add-section`; moved to `section` subgroup for Phase 12 extensibility
- **`providers set default <provider> --for <type>`** — was `providers set-default`; moved to `set` subgroup for Phase 12 extensibility (`providers set model`, etc.)

### No Change

- **`meetings track`** — retroactively approved as a domain-specific verb under §3.3; command unchanged

## [1.8.0] - 2026-04-02

### Added

- `workmain meetings edit <id>` — edit title, start time, end time, or date on ad-hoc meetings
  (`--title/-l`, `--start/-b`, `--end/-e`, `--date/-d`). Outlook-managed meetings (any meeting
  with an `outlook_id`) are blocked with an actionable error pointing to `workmain calendar import`.
- `time edit --duration/-L` — short form for `--duration` on `time edit`; uppercase pair of `-l`

### Changed

- CLI_STANDARDS.md v1.7: §5.3 reserved table updated with `-l/--title` and `-L/--duration`;
  Violation Register item 18 annotated with `meetings edit` (ID-only, Phase 12 deferral)

## [1.7.0] - 2026-04-01

### Changed — Breaking CLI Changes (CLI Standardization Sprint Part 1)

- **`track` command group removed** — replaced by `time` (e.g. `workmain time add`, `workmain time today`)
- **`clockify sync push/pull/both`** — moved from `track sync` to `clockify sync` subgroup
- **`slack post weekly`** — was `slack post-weekly`; now `slack post <period>` with `weekly` argument
- **`gdocs upload notes/report/clockify/all`** — was `upload-notes/upload-report/upload-clockify/upload-all`; now a `upload` subgroup with subcommands
- **`calendar sync`** — dedicated subcommand (OAuth stub); `calendar today/week/month sync` removed
- **`reports show <id-or-filename>`** — was `reports view <id>`; now unified command supporting int ID or filename
- **`email recipients delete <id>`** — was `email recipients remove <id>`
- **`--skip/-S` on `workmain eod`** — short form changed from `-s` to `-S` (uppercase) to avoid conflict with reserved `-s/--search`
- **`providers costs --provider/-P --month/-M`** — short forms changed from `-p/-m` to `-P/-M`
- **`reports history/list --type/-R`** — short form changed from `-t` to `-R`
- **`time add <description>`** — description argument is now optional; prompts interactively if omitted
- **`clockify sync pull --start/-b`** — short form changed from `-s` to `-b` to avoid conflict with reserved `-s/--search`

### Added

- `workmain calendar sync` — dedicated OAuth stub subcommand (replaces action positional on today/week/month)
- `workmain time` command group (replaces `track`)
- `workmain clockify sync` subgroup with `push`, `pull`, `both` subcommands
- `workmain gdocs upload` subgroup with `notes`, `report`, `clockify`, `all` subcommands
- `workmain slack post <period>` — extensible period argument (only `weekly` implemented)

## [1.6.10] - 2026-03-31

### Added

- `workmain eod --date/-d YYYY-MM-DD` — run the full EOD pipeline for a past date (e.g.
  when EOD was missed and needs to be run the following morning). The backdated date drives
  meeting condensation, report generation, Clockify PDF pull, gdocs upload, and email draft.
  Header displays `(backdated — running Mar 31)` note when a past date is specified.
- `workmain reports save <template> --date/-d YYYY-MM-DD` — generate a report for a
  specific date instead of today. Used internally by backdated EOD and also available
  standalone.

### Fixed

- Backdated EOD gdocs step: `upload-all` was called without `--date`, causing notes,
  report, and Clockify PDF to be looked up against today instead of the target date.

## [1.6.9] - 2026-03-27

### Fixed

- **Permanent duplicate meetings from series-UID → synthetic-UID mismatch**: recurring
  meetings imported before RRULE expansion (pre-v1.5.4) stored the bare series UID as
  `outlook_id`. After RRULE expansion was added, subsequent imports generated synthetic
  UIDs (`{series_uid}_{YYYYMMDDTHHMMSS}`) for each occurrence and could not match the
  old records (fallback match only covers `outlook_id IS NULL`), creating permanent
  duplicate rows. The v1.6.6 orphan cleanup could not resolve duplicates where the
  note-bearing record held the old series UID.
- Root fix: removed the `i == 0` exception in `_expand_rrule_occurrences` — all RRULE
  occurrences now receive synthetic UIDs; the series UID is stored only in
  `outlook_recurring_id`, never in `outlook_id`. This removes the ambiguity entirely.
- One-time migration (`scripts/migrate_series_uids.py`) re-keyed 16 existing records
  and deleted 6 zero-note synthetic counterparts. Post-migration: 5 visible duplicate
  meetings for 2026-03-30 collapsed to 3; invariant `outlook_id != outlook_recurring_id`
  now holds for all recurring occurrence records (verified: 0 violations).

### Added

- `migrate_series_uid_records(session, dry_run=False)` in `ics_parser.py` — callable
  migration function used by both the script and the test suite.
- `scripts/migrate_series_uids.py` — CLI wrapper for the migration with `--dry-run`.
- Tests 17–19 in `test_ics_import.py` covering migration re-key, counterpart deletion,
  and conflict detection.

### Changed

- `workmain/utils/ics_parser.py` v1.4 → v1.5: synthetic UIDs for all RRULE occurrences;
  `migrate_series_uid_records()` added.
- `tests/test_ics_import.py` v1.2 → v1.3: tests 01, 03, 12, 13 updated for new UID
  format; tests 17–19 added.

## [1.6.8] - 2026-03-27

### Fixed

- **Stale note reappearing after deletion**: after deleting today's meeting notes and
  re-running `meetings condense`, the same old summary was regenerated. Root cause:
  the condenser queried all notes for `meeting_id` with no date filter — historical
  notes from previous recurring occurrences sharing the same `meeting_id` were
  included, so deletion of today's notes had no effect on the condensation input.
  Fix: condenser notes query now scopes to `Note.created_date == meeting_date`
  (the date of the specific occurrence being condensed). `get_note_count` gains an
  optional `meeting_date` parameter for the same scoping; all condense call sites
  (EOD condense step, `meetings condense` picker and gate) now pass it.
- **Cost always showing $0.000000**: `end_report()` sets `_current_report = None`
  before the caller could read it, so the cost display in `meetings condense` always
  showed zero. Fix: `end_report` now stores the completed report in `_last_completed`;
  the display reads from there instead.

### Changed

- `workmain/ai/note_condenser.py` v1.6 → v1.7: date-scoped notes query in both
  `condense_meeting` and `needs_condensation`.
- `workmain/database/repositories/meetings_repo.py` v1.7 → v1.8: `get_note_count`
  gains optional `meeting_date: Optional[date]` parameter.
- `workmain/cli/commands/meetings.py` v3.3 → v3.4: condense picker and gate pass
  `meeting_date`; cost display reads `_last_completed`.
- `workmain/cli/commands/eod.py` v1.6 → v1.7: condense step passes `meeting_date`
  to both `get_note_count` calls.
- `workmain/ai/cost_tracker.py` v1.0 → v1.1: `_last_completed` attribute added;
  `end_report` stores completed report there before clearing `_current_report`.

## [1.6.7] - 2026-03-27

### Fixed

- **ifo-only note condensation gate**: meetings with only `[info-only]` notes were
  silently skipped during EOD condensation and `meetings condense`, so the
  "Attended \<Meeting\>" default summary was never generated and no time entry was
  created. Root cause: `get_note_count(exclude_ifo=True)` returned 0 for ifo-only
  meetings, and both call sites treated 0 as "no notes, skip". Fix: gate check now
  uses `get_note_count(exclude_ifo=False)` to detect any notes exist; the condenser
  itself filters ifo notes and returns the correct default.
- **Why this surfaced now**: bug was latent since Phase 5.1 but only triggered after
  the v1.6.6 calendar import hotfix, which introduced per-occurrence RRULE expansion.
  New recurring meeting rows start with zero notes; if the first note logged is
  `[info-only]`, the meeting hit the bug immediately.

### Changed

- `workmain/cli/commands/eod.py` v1.5 → v1.6: condense step gate uses
  `exclude_ifo=False`; ifo-only meetings display "(ifo-only → default summary)" label.
- `workmain/cli/commands/meetings.py` v3.2 → v3.3: condense command gate uses
  `exclude_ifo=False`; ifo-only path shows distinct status line before calling condenser.

## [1.6.6] - 2026-03-27

### Fixed

- **Calendar import date-migration bug**: when a recurring series' ICS export started
  from a later date than a previous export, the import would move the series master row
  (matched by series UID) to the new date — dragging accumulated notes with it to future
  occurrences. Fix: when a UID match would change the calendar date AND the meeting has
  notes, the existing record is re-keyed to a synthetic UID (preserving notes on the
  original date) and a fresh row is inserted for the new occurrence.
- **Stale-UID orphan accumulation**: when Outlook regenerates a series UID between
  exports, the old UID's row becomes an unreachable duplicate. Fix: after every
  primary UID match, `_find_stale_duplicates()` detects same-title+date+time rows
  with a different `outlook_id` and auto-deletes them if they have zero notes.
- **Import preview**: `_classify_events()` now surfaces `date_shift_notes` status
  with label "notes kept on original date — new occurrence added" so the protection
  is visible before confirming an import.
- Data fix: deleted orphan rows ID 420 and ID 439 (zero notes, stale synthetic UIDs
  duplicating the ACME Daily and Policy Violation touchpoint occurrences for 2026-03-27).

### Changed

- `workmain/utils/ics_parser.py` v1.3 → v1.4: added `_note_count_for()`,
  `_find_stale_duplicates()` helpers; updated `import_events_to_db()` with
  date-shift protection and orphan cleanup; added `Note` import.
- `workmain/cli/commands/calendar.py` v1.2 → v1.3: `date_shift_notes` status in
  `_classify_events()`, `_display_import_preview()`, `_build_summary_str()`, and
  the confirmation prompt.

### Tests

- `tests/test_ics_import.py` v1.1 → v1.2: 3 new tests (14–16) covering date-shift
  with notes, date-shift without notes, and stale-UID orphan deletion. Suite: 145 passed.

## [1.6.5] - 2026-03-20

### Changed

- `docs/` reorganized: dev artifacts (session handoffs, phase specs, hotfix specs)
  moved to gitignored `docs/dev/{handoffs,specs,hotfixes}/`. Living application
  references remain tracked in `docs/` root.
- `CLAUDE.md` v2.2: updated handoff reference to `docs/dev/handoffs/`; added
  Documentation Standards section; updated Architecture entry for `docs/dev/`.
- `.gitignore`: replaced stale per-file doc entries with `docs/dev/` blanket rule.

### Notes

- Consolidates dev-side hotfix merges (v1.6.1–v1.6.4) into main; no code changes
  beyond what was already released via individual hotfix→main merges.

## [1.6.4] - 2026-03-20

### Changed

- Moved 5 legacy Claude Desktop-era manual test scripts to `scripts-deprecated/`:
  `test_time_tracking.py`, `test_database.py`, `test_phase_4_feature_3_4.py`,
  `test_style_system.py`, `test_prompt_builder.py`. These can still be run directly
  via `python3 scripts-deprecated/<file>.py` but are not part of the pytest suite.

### Added

- `tests/test_time_tracking.py` v2.0: full pytest rewrite using `db_session` fixture,
  sentinel date `date(2099, 1, 1)`, and correct method names
  (`get_category_breakdown_by_date` — the old script called a non-existent method,
  silently failing cleanup every run and leaking 4 time entries each time)
- `docs/TESTING_STANDARDS.md` v1.0: comprehensive testing guide — how to run the suite,
  `db_session` fixture contract, sentinel date pattern, rules for new tests,
  `scripts-deprecated/` inventory, test file inventory, and phase-addition workflow
- Updated `CLAUDE.md` v2.1: §6 (Test Files) now references testing standards explicitly;
  `scripts-deprecated/` listed in Key Directories; `docs/TESTING_STANDARDS.md` added to
  Deep Reference Docs table

### Notes

- Suite baseline: **142 passed, 0 failed, 0 errors**

## [1.6.3] - 2026-03-20

### Fixed

- `tests/test_phase_4_feature_3_4.py` v1.2: renamed all chained helper functions
  from `test_*` → `_run_*` so pytest no longer discovers and runs `_run_meeting_creation()`
  as a standalone test (it was committing "Test Standup (Auto-created)" meetings with
  today's date on every pytest invocation with no cleanup path)
- `tests/test_style_system.py` v1.1: same rename treatment — eliminates 5 pre-existing
  fixture-not-found errors (`adapter` fixture) from the test output
- One-time cleanup of 8 additional leaked "Test Standup (Auto-created)" meetings

## [1.6.2] - 2026-03-20

### Fixed

- `tests/conftest.py` v2.1: replaced pattern-based cleanup with SQLAlchemy 2.0
  transaction isolation (`session.commit → session.flush` + `session.rollback()` at
  teardown) — no test data can ever reach the production database
- `tests/test_recurring_meetings.py` v1.2: removed local `db_session` fixture that
  was overriding conftest and committing data permanently; fixed
  `test_fuzzy_match_case_insensitive` threshold (0.5 → 0.3, previously relied on
  leaked "Team Sync" rows to satisfy the assertion)
- `workmain/cli/commands/email.py` v1.3 + `tests/test_email.py` v1.2: added optional
  `session` parameter to `_get_draft_recipients` / `_generate_draft` so tests can
  thread the transaction session through for cross-session visibility
- One-time cleanup of ~300 leaked test rows from production database (meetings,
  notes, time entries created by prior test runs without proper isolation)

## [1.6.1] - 2026-03-19

### Fixed

- `tests/fixtures/week_normal.ics`: added `UNTIL=20260309T235959Z` to bound RRULE
  to a single occurrence — the v1.5.4 RRULE expansion was expanding the recurring
  test event to 500 rows, causing 4 `test_ics_import.py` count assertions to fail
- `test_gdrive.py::test_03_already_uploaded_false`: changed sentinel from
  `Daily_Notes_20260310.md` (now a real production DB record) to far-future date
  `20991231` which is guaranteed to never exist
- `test_ai_clients.py::test_gemini_generation`: raised `max_tokens` from 20 → 100;
  gemini-2.5-flash was returning `MAX_TOKENS` with empty content at 20 tokens
- `templates_engine/__init__.py` v1.3: added `validate_template()` module-level
  convenience function; `test_templates.py` was importing it as a standalone
  function that did not exist (only `TemplateValidator.validate_template()` existed)

## [1.6.0] - 2026-03-19

### Changed

- **BREAKING:** `workmain report` command group renamed to `workmain reports`
  (plural) for consistency with `note`/`notes` convention. All subcommands
  (`costs`, `list`, `preview`, `save`, `send`, `show`) move unchanged.
  Update any external scripts referencing `workmain report`.

### Added

- `workmain eod` is now day-aware: Thursday adds `slack post-weekly` step;
  Friday adds `reports save weekly_client` and `email save weekly_client` steps;
  Mon–Wed behaviour unchanged
- `--skip weekly` flag on `workmain eod` skips all day-specific weekly steps;
  silently no-ops on Mon–Wed
- `workmain eod --dry-run` now shows correct day-appropriate step sequence
- `workmain reports history [--limit N] [--type TYPE]` — list past generated
  reports from the database with Rich table output (ID, type, date, Slack status,
  content preview)
- `workmain reports view <id>` — display full stored content of a report in a
  Rich Panel
- `workmain reports resend <id>` — recreate email draft from stored report
  content; stages to staging/reports/<type>_<date>.md and invokes email pipeline

### Fixed

- `workmain templates preview` no longer raises
  `ImportError: cannot import name 'get_session'` — migrated to `get_db()`
  pattern (FEATURE_BACKLOG Item 18)

### Tests

- `tests/test_eod_pipeline.py` v1.0: 9 test cases — day detection,
  --skip weekly, --dry-run step labels
- `tests/test_report_history.py` v1.0: 12 test cases — history filtering,
  view by ID, resend staging and abort paths

## [1.5.6] - 2026-03-13

### Fixed

- `workmain meetings condense` no longer feeds prior AI-generated summary notes back
  into the condensation prompt. Each run creates a note with `source='condensed'`
  (previously `source='meeting'`, same as real user notes), which is now excluded from
  both the condenser query and the `get_note_count` display. 58 existing condensed notes
  in the database were backfilled to `source='condensed'` via a one-time data migration.

## [1.5.5] - 2026-03-12

### Fixed

- `workmain track edit --time` short flag changed from `-t` to `-T` to match `track add`
  and CLI standardization sprint conventions. Previously `-T` would error with "No such option".
- `workmain track edit --help` now includes a note pointing to `workmain time today`
  as the source for entry IDs needed to edit a time entry.

## [1.5.4] - 2026-03-12

### Fixed

- `workmain calendar import` now correctly expands recurring VEVENTs into individual
  occurrence rows. Previously, a series master VEVENT with RRULE created only one
  `Meeting` row (the DTSTART date), causing `calendar today/week` to show no future
  occurrences. Fix: `ics_parser.py` uses `dateutil.rrulestr` to expand RRULE into one
  `ICSEvent` per occurrence (cap 500). First occurrence keeps the series UID for
  backward compatibility; subsequent occurrences get deterministic synthetic UIDs
  (`{series_uid}_{YYYYMMDDTHHMMSS}`) so re-imports are idempotent. EXDATE dates
  excluded. UNTIL=...Z values converted from UTC to local naive. `outlook_recurring_id`
  now set from `recurring_series_uid` on insert and backfilled on update if NULL.
  Import header updated to show series count and expanded occurrence count.

## [1.5.3] - 2026-03-11

### Fixed

- `workmain notes meeting "<title>"` now correctly returns notes for recurring meetings.
  Root cause: `get_by_title()` returned the most-recent meeting row by `start_time DESC`,
  which for Outlook-imported recurring meetings is a future occurrence with no notes linked.
  Fix: added `NotesRepository.get_by_meeting_title()` which JOINs notes with meetings on
  title (case-insensitive), bypassing the instance-ID mismatch entirely. Default behaviour
  (`most_recent_only=True`) shows notes from the most recent date with notes; `-H` flag
  shows all instances.

## [1.5.2] - 2026-03-10

### Fixed

- `workmain gdocs upload-all` (and all gdocs upload commands) now silently
  refresh expired Google access tokens instead of incorrectly reporting
  "Not authenticated". Root cause: `_require_auth()` checked `creds.valid`
  which is False on expiry even when a valid refresh token exists.
  Fix: `_require_auth()` now calls `get_credentials()` which handles refresh
  transparently. Only surfaces an auth error when interactive login is
  genuinely required.

## [1.5.1] - 2026-03-10

### Fixed

- `workmain slack post-weekly` no longer fails with `Error: No such option: --start` —
  report generation now calls the Python API directly (`get_report_generator()`) instead
  of a subprocess with invalid `--start`/`--end` flags that were removed from `report save`

## [1.5.0] - 2026-03-10

### Added

- `workmain slack` command group (5 commands)
- `workmain slack setup` — interactive setup checklist guiding Slack app creation,
  token config, and channel setup; checks each step, shows ✓/✗/?
- `workmain slack auth [--reauth]` — validates Bot Token via auth.test, caches
  workspace name in config.json; --reauth forces re-validation after token replacement
- `workmain slack status` — shows auth state, default channel, and last 5 reports
  posted to Slack (queried from reports table)
- `workmain slack channel set <channel>` — sets default posting channel in config.json,
  normalises with/without # prefix
- `workmain slack post-weekly` — Thursday draft workflow: report generation/stale-check →
  Rich preview → [DRAFT — For Review] label → approve/edit/cancel → post to Slack → DB record
  Flags: --date/-d, --channel, --dry-run, --force, --regenerate
- `workmain/integrations/slack` module: auth.py, client.py, **init**.py
- `SlackClient` with test_connection(), post_message()
- `format_for_slack()` — Markdown → Slack mrkdwn conversion
- `already_posted()` — duplicate-post detection via reports.slack_message_ts
- `get_slack_client()` singleton factory
- Config helpers: load_slack_config(), save_slack_config(), get_default_channel()
- Migration 006: ALTER TABLE reports adds slack_channel TEXT, slack_workspace_name TEXT

### Tests

- `tests/test_slack.py` v1.0: 20 test cases, all Slack API mocked

## [1.4.3] - 2026-03-09

### Fixed

- `workmain gdocs auth` no longer crashes with `rich.errors.MarkupError` — `[dim]`
  tag was split across two `console.print()` calls; merged into a single call

## [1.4.2] - 2026-03-09

### Fixed

- `workmain calendar import` dry-run now correctly classifies manually-created
  meetings as `(unchanged)` or `(updated)` instead of `(new)` by adding a
  title+date fallback match when no `outlook_id` is found in the database;
  `outlook_id` is backfilled on match so future imports use the fast exact-UID path
- Fixed `UniqueViolation` crash when Outlook ICS exports contain both a recurring
  series master event and a specific occurrence with the same UID — `parse_ics_file()`
  now deduplicates by UID before returning (last occurrence wins)

## [1.4.1] - 2026-03-09

### Fixed

- `workmain today` updated for Phase 6 & 7: calendar sync in morning startup,
  corrected eod 7-step listing (4a/4b split, gdocs step 6), added gdocs commands
- `workmain status` updated with Phase 6 (Outlook) and Phase 7 (Google Drive) rows;
  footer now reflects Phase 7 complete / ready for Phase 8

### Docs

- `FEATURE_BACKLOG.md` v3.4: logged 3 new deferred items — `datetime.utcnow()`
  deprecation, `test_database.py` missing engine fixture, `test_templates.py`
  stale import (all targeting Phase 13)

## [1.4.0] - 2026-03-09

### Added

- Phase 7: Google Drive Integration — daily artifacts archived automatically at EOD
- `workmain gdocs` command group — `auth`, `status`, `upload-notes`, `upload-report`,
  `upload-clockify`, `upload-all` with `--dry-run` and `--force` flags
- Google Drive OAuth2 WSL-safe flow (`run_console`) — no browser spawn required
- Drive folder structure: `{GDRIVE_TIMECARDS_ROOT}/YYYYMM/Raw_Notes|Reports|Clockify/`
- Folder ID cache at `~/.workmain/integrations/gdrive/cache.json` (chmod 600)
- `gdrive_uploads` table for upload tracking and duplicate prevention
- `GDriveRepository` with `record_upload`, `already_uploaded`, `get_uploads_for_date`
- `workmain eod` Step 6 — `gdocs upload-all` (Complete promoted to Step 7)
- `--skip gdocs` flag added to `workmain eod`
- Notes markdown formatter (§3.8): tag brackets, 24h time, ascending order

### Changed

- `workmain/integrations/outlook_client.py` moved to `workmain/integrations/outlook/client.py`
- `~/.workmain/` directory restructured: `integrations/{clockify,outlook,gdrive}/`
- `GDRIVE_TIMECARDS_ROOT` env var added to `.env` and `.env.example`
- `workmain eod` expanded from 6 to 7 steps

## [1.3.1] - 2026-03-06

### Fixed

- `workmain eod` Step 4: replaced stale `report daily --send` with
  `report save daily_internal` + `email save daily_internal` (split 4a/4b)
- `workmain eod` Step 5: replaced passive PDF filesystem scan with active
  `clockify report save daily` pull to `staging/clockify/`
- `workmain clockify report` redesigned: `{get}` removed, `save <period>`
  subcommand added (`daily` default, `weekly`, `monthly`), output staged to
  `staging/clockify/`, `--start/-b` and `--end/-e` flag standard compliance

### Changed

- Renamed `output/` → `staging/` across entire codebase and gitignore
- Added `staging/clockify/` and `staging/notes/` directories
- Gitignore strategy: track directories via `.gitkeep`, ignore contents
- Added `--skip email` flag to `workmain eod` (skips 4b only; `--skip report`
  skips both 4a and 4b as a unit)

## [1.3.0] - 2026-03-05

### Added

- Phase 6: Outlook Integration (ICS-first path; live OAuth sync deferred to future phase)
- `workmain calendar` command group — today/week/month views, ICS import pipeline
- `workmain email` command group — preview/save/send draft commands, recipient management
- `workmain email recipients` nested group — list, add, remove
- `workmain email assign/unassign` — per-template to/cc assignment
- ICS import pipeline with classify-before-write, dry-run, silent, and batch-confirm modes
- Recurring event marker (↻) in calendar views
- Draft generation from report files with auto subject derivation (daily/weekly/monthly)
- Draft files saved to `output/email/<template>_<YYYYMMDD_HHMMSS>.txt`
- `email list/show` commands for draft management
- Global `NotImplementedError` → clean stub handler in `WorkmAInGroup` (Gate 0)
- `docs/OAUTH_SETUP.md` — placeholder OAuth setup guide referenced by all stubs
- `workmain/utils/ics_parser.py` — ICS parse/import engine with PST/PDT timezone normalization
- `workmain/integrations/outlook_client.py` — OAuth stub (NotImplementedError)
- `workmain/database/repositories/email_repository.py` — EmailRepository CRUD
- Migration 004: `recipients` and `report_recipients` tables
- `tests/test_ics_import.py` — 12 ICS parser/import test cases
- `tests/test_email.py` — 8 email repository and draft pipeline test cases
- `tests/conftest.py` — shared db_session fixture with test data cleanup

### Changed

- `workmain/cli/interface.py` v1.9.0 — registered `calendar` and `email` command groups
- `workmain/__version__.py` → v1.3.0
- `workmain/database/models.py` v1.5 — added Recipient and ReportRecipient models

### Notes

- Live Outlook calendar sync (OAuth) remains a stub — use `calendar import <file.ics>` for ICS export path
- Live email send (OAuth) remains a stub — use `email save <template>` + `email show <n>` for draft review
- ICS-first path chosen per Phase 6 spec: OAuth is a separate future gate requiring Azure AD app registration

## [1.2.0]

### Added

- CLI Standardization Sprint complete - unified notes/meetings groups, standardized flags, eod command, today rewrite

## [1.1.0] - 2026-01-27

### Added

- Meeting IDs now always visible in all displays (format: [#42] Title)
- Interactive pickers show dates for recurring meeting disambiguation
- Military time format support in meetings (0900, 1430, etc.)
- `--meeting` flag to `track add` for linking time entries to meetings
- `--notes` flag to `track add --meeting` for simultaneous note creation
- Time tracking prompt when adding notes to meetings
- `meetings delete` alias for improved discoverability
- Meeting ID support in `meetings show` command
- `--date` flag to `meetings show` for recurring instance selection
- `--include-weekends` flag for daily recurring meetings
- `meetings track` command to create time entries from meetings
- PostgreSQL trigram indexes for O(log N) fuzzy matching performance

### Changed

- **BREAKING:** Daily recurring meetings now default to workdays only (Mon-Fri). Use `--include-weekends` to include Sat/Sun.
- `--until` parameter is now optional for recurring meetings (defaults to +90 days from start)
- Fuzzy matching now uses PostgreSQL pg_trgm extension with GIN index for improved performance
- All commands migrated to `get_db()` session management pattern for consistency

### Fixed

- Military time format (0645, 1430) now accepted in meetings commands (previously required colon)
- Recurring meeting pickers now show dates to distinguish instances
- Meeting IDs now displayed in list view (previously only in details)
- `meetings show` defaults to today's instance for recurring meetings
- Help text formatting improved in meetings commands

### Removed

- Placeholder command groups (config, provider, clients, recipients, notifications) moved to FEATURE_BACKLOG.md

### Database

- Migration 003: Added pg_trgm extension and GIN indexes on meetings.title, notes.title
- Added index on time_entries.meeting_id for improved join performance

## [1.0.0] - 2026-01-16

### Added

- Phase 5: Clockify integration complete
- 38 working CLI commands
- Bidirectional time tracking sync
- PDF report downloads
- Meeting condensation with AI
- Recurring meeting creation
- Template system with extensibility

## [0.9.0] - 2025-12-26

### Added

- Phase 4: AI integration
- Claude and Gemini provider support
- Automated report generation
- Note condensation
- Cost tracking

## [0.8.0]

### Added

- Phase 4 Features 1-2 (providers CLI, bulk meeting notes, AI condensation)

## [0.7.0]

### Added

- Phase 4 Days 1-7 (AI integration core)

## [0.6.0]

### Added

- Phase 3.5 complete (template extensibility)

## [0.5.0]

### Added

- Phase 3 complete (template system)

## [0.4.0]

### Added

- Phase 2 complete with all 24 commands

## [0.3.0]

### Added

- Phase 2 tasks feature

## [0.2.0]

### Added

- Phase 2 complete (CLI, notes, meetings, time tracking)

## [0.1.0]

### Added

- Initial structure
