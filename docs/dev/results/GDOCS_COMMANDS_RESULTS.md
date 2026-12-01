# gdocs Commands on the Service Layer and the Output Module — Implementation Results

**Status:** Active

**Author:** Anvil

**Date:** 20261201

**Spec:** `../specs/GDOCS_COMMANDS_SPEC.md`

**Released as:** set by `/closeout`

---

## 1. Summary

Drafted at step 4; step 6 completes every section.

## 2. What shipped, by step

Completed at step 6.

## 3. Acceptance criteria

Completed at step 6.

## 4. Deviations and decisions

Completed at step 6.

## 5. Verification

### Earlier tests and their replacements

Each test of the gdocs commands or their helpers before this work, and the test that replaces it (spec DR14; AC5.1). Error exits are tested at the service and their wiring by `tests/test_output.py::TestWiring` (`docs/standards/6-testing.md` §6.2).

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

## 6. Follow-ups

Completed at step 6.
