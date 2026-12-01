"""
Tests for workmain/services/gdrive_service.py.

The use cases (upload, summarise, get_status) run on fake_uow with an
autospec of DriveArchive. DriveArchive.upload runs on the test database with
an autospec of GDriveClient, and a spy on record_scope(). open_archive,
authenticate and load_auth run with the auth.py functions they call replaced
by autospecs. Nothing reaches Google or the real ~/.workmain/.
"""

from datetime import date, datetime
from pathlib import Path
from unittest.mock import NonCallableMagicMock, create_autospec, patch

import pytest
from sqlalchemy.orm import Session

from tests.mocks.fake_unit_of_work import FakeUnitOfWork
from workmain.database.connection import DatabaseConnection
from workmain.database.models import GDriveUpload
from workmain.database.repositories.gdrive_repository import GDriveRepository
from workmain.integrations.gdrive import auth as gdrive_auth
from workmain.integrations.gdrive import cache as folder_cache
from workmain.integrations.gdrive.client import GDriveClient, GDriveClientError
from workmain.services import clockify_service, gdrive_service
from workmain.services.exceptions import IntegrationError, ServiceValidationError
from workmain.services.gdrive_service import (
    ArchivedFile,
    DriveArchive,
    DriveAuthState,
    DriveUploadAttempt,
)

ROOT = "ZqvTimecards"
DAY = date(2099, 1, 2)
FILENAMES = {
    "notes": "Daily_Notes_20990102.md",
    "report": "daily_internal_2099-01-02.md",
    "clockify": "Clockify_20990102.pdf",
}
SUBFOLDERS = {"notes": "Raw_Notes", "report": "Reports", "clockify": "Clockify"}
FOLDER_IDS = {"root": "zqv-month", "Raw_Notes": "zqv-notes", "Reports": "zqv-reports",
              "Clockify": "zqv-clockify"}
RECORD_WARNING = "Uploaded Daily_Notes_20990102.md to Drive (file id zqv-file-1), but ..."


@pytest.fixture
def staging(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the three staging folders under tmp_path; return tmp_path."""
    monkeypatch.setattr(gdrive_service, "NOTES_DIR", tmp_path / "notes")
    monkeypatch.setattr(gdrive_service, "REPORTS_DIR", tmp_path / "reports")
    monkeypatch.setattr(clockify_service, "CLOCKIFY_DIR", tmp_path / "clockify")
    return tmp_path


@pytest.fixture
def archive() -> NonCallableMagicMock:
    """An autospec of DriveArchive that uploads nothing and records nothing."""
    fake = create_autospec(DriveArchive, instance=True)
    fake.root_name = ROOT
    fake.upload.return_value = ArchivedFile(
        drive_file_id="zqv-file-1", folder=f"{ROOT}/209901/Raw_Notes/", warning=None
    )
    return fake


def _seed_note(store: dict, content: str, tags: list[str], created_at: datetime) -> None:
    rows = store.setdefault("notes", {})
    note_id = max(rows, default=0) + 1
    rows[note_id] = {
        "id": note_id, "content": content, "tags": tags, "source": "ad-hoc",
        "created_at": created_at, "meeting_id": None, "project_id": None, "client_id": None,
    }


def _seed_upload(store: dict, artifact: str, filename: str, upload_date: date) -> None:
    rows = store.setdefault("gdrive_uploads", {})
    upload_id = max(rows, default=0) + 1
    rows[upload_id] = {
        "id": upload_id, "local_path": f"/zqv/{filename}", "drive_file_id": f"zqv-old-{upload_id}",
        "drive_folder_id": "zqv-folder", "filename": filename, "upload_type": artifact,
        "upload_date": upload_date, "created_at": datetime(2099, 1, 2, 20, upload_id),
    }


def _stage(staging: Path, artifact: str) -> Path:
    folder = {"report": "reports", "clockify": "clockify"}[artifact]
    path = staging / folder / FILENAMES[artifact]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"zqv staged content")
    return path


def _upload_notes_markdown(
    fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path
) -> str:
    gdrive_service.upload(fake_uow, archive, "notes", DAY, force=False, dry_run=False)
    return (staging / "notes" / FILENAMES["notes"]).read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# upload: notes
# ---------------------------------------------------------------------------


class TestUploadNotes:

    def test_writes_the_markdown_and_uploads_it_through_the_archive(
        self, fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path
    ) -> None:
        _seed_note(fake_uow.store, "ZqvNote", ["internal-only"], datetime(2099, 1, 2, 9, 30))

        result = gdrive_service.upload(fake_uow, archive, "notes", DAY, force=False, dry_run=False)

        local_path = staging / "notes" / FILENAMES["notes"]
        archive.upload.assert_called_once_with("notes", DAY, local_path)
        assert local_path.exists()
        assert result.filters == (("date", DAY),)
        assert result.upload.outcome == "uploaded"
        assert result.upload.filename == FILENAMES["notes"]
        assert result.upload.destination == f"{ROOT}/209901/Raw_Notes/"
        assert result.upload.staging_path == str(local_path)
        assert result.upload.drive_file_id == "zqv-file-1"
        assert (result.upload.note_count, result.upload.file_found, result.upload.hint) == (
            None, None, None,
        )
        assert result.warnings == ()

    def test_already_uploaded_without_force_returns_already_uploaded_and_uploads_nothing(
        self, fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path
    ) -> None:
        _seed_upload(fake_uow.store, "notes", FILENAMES["notes"], DAY)

        result = gdrive_service.upload(fake_uow, archive, "notes", DAY, force=False, dry_run=False)

        assert result.upload.outcome == "already uploaded"
        assert "--force uploads another copy" in result.upload.hint
        archive.upload.assert_not_called()
        assert not (staging / "notes" / FILENAMES["notes"]).exists()

    def test_force_uploads_over_an_existing_record(
        self, fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path
    ) -> None:
        _seed_upload(fake_uow.store, "notes", FILENAMES["notes"], DAY)

        result = gdrive_service.upload(fake_uow, archive, "notes", DAY, force=True, dry_run=False)

        assert result.upload.outcome == "uploaded"
        archive.upload.assert_called_once()

    def test_dry_run_counts_the_days_notes_and_writes_and_uploads_nothing(
        self, fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path
    ) -> None:
        _seed_note(fake_uow.store, "ZqvOne", ["internal-only"], datetime(2099, 1, 2, 9, 0))
        _seed_note(fake_uow.store, "ZqvTwo", ["client-report"], datetime(2099, 1, 2, 10, 0))
        _seed_note(fake_uow.store, "ZqvOtherDay", ["client-report"], datetime(2099, 1, 3, 9, 0))

        result = gdrive_service.upload(fake_uow, archive, "notes", DAY, force=False, dry_run=True)

        assert result.upload.outcome == "dry run"
        assert result.upload.note_count == 2
        assert result.upload.file_found is None
        archive.upload.assert_not_called()
        assert not (staging / "notes").exists()

    def test_dry_run_of_an_uploaded_day_without_force_returns_already_uploaded(
        self, fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path
    ) -> None:
        _seed_upload(fake_uow.store, "notes", FILENAMES["notes"], DAY)

        result = gdrive_service.upload(fake_uow, archive, "notes", DAY, force=False, dry_run=True)

        assert result.upload.outcome == "already uploaded"
        archive.upload.assert_not_called()

    def test_a_record_failure_is_returned_among_the_warnings(
        self, fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path
    ) -> None:
        archive.upload.return_value = ArchivedFile(
            drive_file_id="zqv-file-1", folder=f"{ROOT}/209901/Raw_Notes/", warning=RECORD_WARNING
        )

        result = gdrive_service.upload(fake_uow, archive, "notes", DAY, force=False, dry_run=False)

        assert result.upload.outcome == "uploaded"
        assert result.warnings == (RECORD_WARNING,)

    def test_an_archive_integration_error_propagates(
        self, fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path
    ) -> None:
        archive.upload.side_effect = IntegrationError("Drive API error: zqv")

        with pytest.raises(IntegrationError, match="zqv"):
            gdrive_service.upload(fake_uow, archive, "notes", DAY, force=False, dry_run=False)

    def test_markdown_shows_each_notes_tag_time_and_content_under_the_days_heading(
        self, fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path
    ) -> None:
        _seed_note(fake_uow.store, "Kicked off implementation.", ["carry-forward"],
                   datetime(2099, 1, 2, 14, 5))
        _seed_note(fake_uow.store, "Finished the spec review.", ["internal-only"],
                   datetime(2099, 1, 2, 9, 30))

        md = _upload_notes_markdown(fake_uow, archive, staging)

        assert md.startswith("# Daily Notes — 2099-01-02\n")
        assert md.index("## [internal-only] 09:30") < md.index("## [carry-forward] 14:05")
        assert "## [internal-only] 09:30\nFinished the spec review.\n" in md
        assert "## [carry-forward] 14:05\nKicked off implementation.\n" in md
        assert "*Generated by WorkmAIn on" in md

    def test_markdown_of_a_day_without_notes_has_the_heading_and_footer_only(
        self, fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path
    ) -> None:
        md = _upload_notes_markdown(fake_uow, archive, staging)

        assert "# Daily Notes — 2099-01-02" in md
        assert "*Generated by WorkmAIn on" in md
        assert "## [" not in md

    def test_markdown_shows_several_tags_as_space_separated_brackets(
        self, fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path
    ) -> None:
        _seed_note(fake_uow.store, "Blocker still open.",
                   ["blocker", "carry-forward", "internal-only"], datetime(2099, 1, 2, 11, 0))

        md = _upload_notes_markdown(fake_uow, archive, staging)

        assert "## [blocker] [carry-forward] [internal-only] 11:00\nBlocker still open." in md

    def test_markdown_shows_a_note_without_tags_as_internal_only(
        self, fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path
    ) -> None:
        _seed_note(fake_uow.store, "Quick observation.", [], datetime(2099, 1, 2, 16, 45))

        md = _upload_notes_markdown(fake_uow, archive, staging)

        assert "## [internal-only] 16:45\nQuick observation." in md


# ---------------------------------------------------------------------------
# upload: report and Clockify
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("artifact", ["report", "clockify"])
class TestUploadStagedFile:

    def test_uploads_the_staged_file_through_the_archive(
        self, fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path,
        artifact: str,
    ) -> None:
        local_path = _stage(staging, artifact)

        result = gdrive_service.upload(fake_uow, archive, artifact, DAY, force=False, dry_run=False)

        archive.upload.assert_called_once_with(artifact, DAY, local_path)
        assert result.upload.outcome == "uploaded"
        assert result.upload.filename == FILENAMES[artifact]
        assert result.upload.destination == f"{ROOT}/209901/{SUBFOLDERS[artifact]}/"
        assert result.upload.staging_path == str(local_path)
        assert result.upload.drive_file_id == "zqv-file-1"

    def test_already_uploaded_without_force_returns_already_uploaded(
        self, fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path,
        artifact: str,
    ) -> None:
        _stage(staging, artifact)
        _seed_upload(fake_uow.store, artifact, FILENAMES[artifact], DAY)

        result = gdrive_service.upload(fake_uow, archive, artifact, DAY, force=False, dry_run=False)

        assert result.upload.outcome == "already uploaded"
        assert "--force uploads another copy" in result.upload.hint
        archive.upload.assert_not_called()

    def test_force_uploads_over_an_existing_record(
        self, fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path,
        artifact: str,
    ) -> None:
        _stage(staging, artifact)
        _seed_upload(fake_uow.store, artifact, FILENAMES[artifact], DAY)

        result = gdrive_service.upload(fake_uow, archive, artifact, DAY, force=True, dry_run=False)

        assert result.upload.outcome == "uploaded"
        archive.upload.assert_called_once()

    def test_a_missing_staged_file_raises_naming_the_command_that_makes_it(
        self, fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path,
        artifact: str,
    ) -> None:
        command = {
            "report": "workmain reports save daily_internal",
            "clockify": "workmain clockify report save daily",
        }[artifact]

        with pytest.raises(ServiceValidationError) as excinfo:
            gdrive_service.upload(fake_uow, archive, artifact, DAY, force=False, dry_run=False)

        assert "2099-01-02" in str(excinfo.value)
        assert command in str(excinfo.value)
        archive.upload.assert_not_called()

    def test_dry_run_of_a_staged_file_reports_it_found(
        self, fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path,
        artifact: str,
    ) -> None:
        _stage(staging, artifact)

        result = gdrive_service.upload(fake_uow, archive, artifact, DAY, force=False, dry_run=True)

        assert result.upload.outcome == "dry run"
        assert (result.upload.file_found, result.upload.hint, result.upload.note_count) == (
            True, None, None,
        )
        archive.upload.assert_not_called()

    def test_dry_run_of_a_missing_file_reports_it_with_the_command_that_makes_it(
        self, fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path,
        artifact: str,
    ) -> None:
        command = {
            "report": "workmain reports save daily_internal",
            "clockify": "workmain clockify report save daily",
        }[artifact]

        result = gdrive_service.upload(fake_uow, archive, artifact, DAY, force=False, dry_run=True)

        assert result.upload.outcome == "dry run"
        assert result.upload.file_found is False
        assert command in result.upload.hint
        archive.upload.assert_not_called()


# ---------------------------------------------------------------------------
# summarise
# ---------------------------------------------------------------------------


def _attempt(
    fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, artifact: str, dry_run: bool = False
) -> DriveUploadAttempt:
    uow = FakeUnitOfWork(store=fake_uow.store)
    result = gdrive_service.upload(uow, archive, artifact, DAY, force=False, dry_run=dry_run)
    return DriveUploadAttempt(artifact=artifact, result=result, error=None)


class TestSummarise:

    def test_all_three_uploaded_has_no_error(
        self, fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path
    ) -> None:
        _stage(staging, "report")
        _stage(staging, "clockify")
        attempts = [_attempt(fake_uow, archive, a) for a in gdrive_service.ARTIFACTS]

        result = gdrive_service.summarise(DAY, ROOT, attempts)

        assert result.filters == (("date", DAY),)
        assert [(r.artifact, r.outcome, r.filename, r.destination) for r in result.uploads.rows] == [
            (a, "uploaded", FILENAMES[a], f"{ROOT}/209901/{SUBFOLDERS[a]}/")
            for a in ("notes", "report", "clockify")
        ]
        assert result.uploads.total == 3
        assert (
            result.totals.uploaded, result.totals.already_uploaded, result.totals.dry_run,
            result.totals.failed, result.totals.not_reached,
        ) == (3, 0, 0, 0, 0)
        assert result.error is None

    def test_a_failed_attempt_and_the_unreached_rows_still_carry_their_destination(
        self, fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path
    ) -> None:
        attempts = [
            _attempt(fake_uow, archive, "notes"),
            DriveUploadAttempt(
                artifact="report", result=None, error=ServiceValidationError("No report")
            ),
        ]

        result = gdrive_service.summarise(DAY, ROOT, attempts)

        assert [(r.artifact, r.outcome, r.destination) for r in result.uploads.rows] == [
            ("notes", "uploaded", f"{ROOT}/209901/Raw_Notes/"),
            ("report", "failed", f"{ROOT}/209901/Reports/"),
            ("clockify", "not reached", f"{ROOT}/209901/Clockify/"),
        ]
        assert (result.totals.uploaded, result.totals.failed, result.totals.not_reached) == (
            1, 1, 1,
        )
        assert type(result.error) is ServiceValidationError
        assert str(result.error) == "1 of 3 Drive uploads failed"

    def test_an_integration_failure_among_the_failures_makes_the_error_an_integration_error(
        self, fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path
    ) -> None:
        attempts = [
            DriveUploadAttempt(artifact="notes", result=None, error=IntegrationError("Drive")),
            DriveUploadAttempt(
                artifact="report", result=None, error=ServiceValidationError("No report")
            ),
            _attempt(fake_uow, archive, "clockify", dry_run=True),
        ]

        result = gdrive_service.summarise(DAY, ROOT, attempts)

        assert isinstance(result.error, IntegrationError)
        assert str(result.error) == "2 of 3 Drive uploads failed"
        assert (result.totals.failed, result.totals.dry_run) == (2, 1)

    def test_already_uploaded_and_dry_run_rows_are_counted_apart(
        self, fake_uow: FakeUnitOfWork, archive: NonCallableMagicMock, staging: Path
    ) -> None:
        _seed_upload(fake_uow.store, "notes", FILENAMES["notes"], DAY)
        attempts = [
            _attempt(fake_uow, archive, "notes"),
            _attempt(fake_uow, archive, "report", dry_run=True),
        ]

        result = gdrive_service.summarise(DAY, ROOT, attempts)

        assert [r.outcome for r in result.uploads.rows] == [
            "already uploaded", "dry run", "not reached",
        ]
        assert (
            result.totals.uploaded, result.totals.already_uploaded, result.totals.dry_run,
            result.totals.failed, result.totals.not_reached,
        ) == (0, 1, 1, 0, 1)
        assert result.error is None


# ---------------------------------------------------------------------------
# get_status
# ---------------------------------------------------------------------------


def _auth_state(authenticated: bool, next_step: str | None = None) -> DriveAuthState:
    return DriveAuthState(
        authenticated=authenticated,
        reason=None if authenticated else "No Google Drive token at /zqv/token.json.",
        next_step=next_step,
        root_name=ROOT,
        token_path="/zqv/token.json",
    )


class TestGetStatus:

    def test_authenticated_shows_the_token_root_cached_folders_and_recent_uploads(
        self, fake_uow: FakeUnitOfWork, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        cache_path = tmp_path / "cache.json"
        cache_path.write_text(
            '{"209902": {"root": "zqv-feb"}, "209901": {"root": "zqv-jan", "Reports": "zqv-r"}}'
        )
        monkeypatch.setattr(folder_cache, "CACHE_PATH", cache_path)
        for i in range(6):
            _seed_upload(fake_uow.store, "notes", f"ZqvFile{i}.md", DAY)

        status = gdrive_service.get_status(fake_uow, _auth_state(True))

        assert (
            status.state.authenticated, status.state.reason, status.state.token_path,
            status.state.root_name, status.state.next_step,
        ) == (True, None, "/zqv/token.json", ROOT, None)
        assert [(r.period, r.name, r.folder_id) for r in status.folders.rows] == [
            ("209901", "root", "zqv-jan"), ("209901", "Reports", "zqv-r"),
            ("209902", "root", "zqv-feb"),
        ]
        assert [r.filename for r in status.recent.rows] == [
            f"ZqvFile{i}.md" for i in (5, 4, 3, 2, 1)
        ]
        assert (status.recent.rows[0].upload_date, status.recent.rows[0].upload_type) == (
            DAY, "notes",
        )
        assert status.filters == ()

    @pytest.mark.parametrize("next_step", ["Run: workmain gdocs auth", None])
    def test_not_authenticated_shows_the_reason_and_next_step_and_reads_nothing(
        self, fake_uow: FakeUnitOfWork, next_step: str | None
    ) -> None:
        _seed_upload(fake_uow.store, "notes", "ZqvFile.md", DAY)

        status = gdrive_service.get_status(fake_uow, _auth_state(False, next_step))

        assert (
            status.state.authenticated, status.state.reason, status.state.token_path,
            status.state.root_name, status.state.next_step,
        ) == (False, "No Google Drive token at /zqv/token.json.", None, None, next_step)
        assert (status.folders.rows, status.recent.rows) == ((), ())
        assert fake_uow.committed is False


# ---------------------------------------------------------------------------
# DriveArchive.upload, on the test database
# ---------------------------------------------------------------------------


class TestDriveArchive:

    @staticmethod
    def _client() -> NonCallableMagicMock:
        client = create_autospec(GDriveClient, instance=True)
        client.ensure_period_structure.return_value = dict(FOLDER_IDS)
        client.upload_file.return_value = "zqv-archived-file"
        return client

    @staticmethod
    def _rows(db_session: Session) -> list[GDriveUpload]:
        db_session.expunge_all()
        return db_session.query(GDriveUpload).filter(
            GDriveUpload.drive_file_id == "zqv-archived-file"
        ).all()

    @pytest.mark.parametrize(
        ("artifact", "mime_type"),
        [("notes", "text/markdown"), ("report", "text/markdown"), ("clockify", "application/pdf")],
    )
    def test_upload_puts_the_file_in_the_months_subfolder_and_records_it_in_a_record_scope(
        self, db_session: Session, tmp_path: Path, artifact: str, mime_type: str
    ) -> None:
        local_path = tmp_path / FILENAMES[artifact]
        local_path.write_bytes(b"zqv")
        client = self._client()

        with patch.object(
            DatabaseConnection, "record_scope", autospec=True,
            side_effect=DatabaseConnection.record_scope,
        ) as spy:
            archived = DriveArchive(client, ROOT).upload(artifact, DAY, local_path)

        spy.assert_called_once()
        client.ensure_period_structure.assert_called_once_with("209901")
        client.upload_file.assert_called_once_with(
            local_path=local_path, folder_id=FOLDER_IDS[SUBFOLDERS[artifact]],
            filename=FILENAMES[artifact], mime_type=mime_type,
        )
        assert archived == ArchivedFile(
            drive_file_id="zqv-archived-file",
            folder=f"{ROOT}/209901/{SUBFOLDERS[artifact]}/",
            warning=None,
        )
        rows = self._rows(db_session)
        assert [
            (r.local_path, r.drive_folder_id, r.filename, r.upload_type, r.upload_date)
            for r in rows
        ] == [(str(local_path), FOLDER_IDS[SUBFOLDERS[artifact]], FILENAMES[artifact],
               artifact, DAY)]

    def test_a_record_that_fails_is_returned_as_the_warning_and_raises_nothing(
        self, db_session: Session, tmp_path: Path
    ) -> None:
        local_path = tmp_path / FILENAMES["notes"]
        local_path.write_bytes(b"zqv")

        with patch.object(GDriveRepository, "record_upload", autospec=True,
                          side_effect=RuntimeError("zqv insert failed")):
            archived = DriveArchive(self._client(), ROOT).upload("notes", DAY, local_path)

        assert archived.drive_file_id == "zqv-archived-file"
        assert archived.warning == (
            "Uploaded Daily_Notes_20990102.md to Drive (file id zqv-archived-file), but "
            "recording the upload failed: zqv insert failed. A later upload of this file "
            "will not be recognised as a duplicate."
        )
        assert self._rows(db_session) == []

    @pytest.mark.parametrize("failing", ["ensure_period_structure", "upload_file"])
    def test_a_drive_client_error_is_raised_as_integration_error_and_records_nothing(
        self, db_session: Session, tmp_path: Path, failing: str
    ) -> None:
        local_path = tmp_path / FILENAMES["notes"]
        local_path.write_bytes(b"zqv")
        client = self._client()
        getattr(client, failing).side_effect = GDriveClientError("zqv quota exceeded")

        with patch.object(
            DatabaseConnection, "record_scope", autospec=True,
            side_effect=DatabaseConnection.record_scope,
        ) as spy, pytest.raises(IntegrationError, match="zqv quota exceeded"):
            DriveArchive(client, ROOT).upload("notes", DAY, local_path)

        spy.assert_not_called()
        assert self._rows(db_session) == []


# ---------------------------------------------------------------------------
# open_archive, authenticate, load_auth
# ---------------------------------------------------------------------------

_AUTH = "workmain.integrations.gdrive.auth"


class TestOpenArchive:

    @pytest.mark.parametrize("value", [None, "", "   "], ids=["unset", "empty", "blank"])
    def test_without_gdrive_timecards_root_raises_service_validation_error(
        self, monkeypatch: pytest.MonkeyPatch, value: str | None
    ) -> None:
        if value is None:
            monkeypatch.delenv("GDRIVE_TIMECARDS_ROOT", raising=False)
        else:
            monkeypatch.setenv("GDRIVE_TIMECARDS_ROOT", value)

        with patch(f"{_AUTH}.get_service", autospec=True) as get_service, \
             pytest.raises(ServiceValidationError, match="GDRIVE_TIMECARDS_ROOT is not set"):
            gdrive_service.open_archive()

        get_service.assert_not_called()

    def test_builds_the_archive_over_a_client_of_the_authenticated_service(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("GDRIVE_TIMECARDS_ROOT", ROOT)

        with patch(f"{_AUTH}.get_service", autospec=True) as get_service, \
             patch("workmain.services.gdrive_service.GDriveClient", autospec=True) as client_cls:
            archive = gdrive_service.open_archive()

        client_cls.assert_called_once_with(get_service.return_value)
        assert archive.root_name == ROOT
        assert archive._client is client_cls.return_value

    def test_missing_client_secrets_raise_service_validation_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("GDRIVE_TIMECARDS_ROOT", ROOT)
        missing = gdrive_auth.GDriveNotConfiguredError("Google Drive credentials not found")

        with patch(f"{_AUTH}.get_service", autospec=True, side_effect=missing), \
             pytest.raises(ServiceValidationError, match="credentials not found") as excinfo:
            gdrive_service.open_archive()

        assert excinfo.value.__cause__ is missing

    @pytest.mark.parametrize(
        "error",
        [
            gdrive_auth.GDriveAuthError("No Google Drive token. Run: workmain gdocs auth"),
            gdrive_auth.GDriveUnreachableError("Google could not be reached or is unavailable"),
        ],
        ids=["auth_error", "unreachable"],
    )
    def test_any_other_auth_failure_raises_integration_error(
        self, monkeypatch: pytest.MonkeyPatch, error: Exception
    ) -> None:
        monkeypatch.setenv("GDRIVE_TIMECARDS_ROOT", ROOT)

        with patch(f"{_AUTH}.get_service", autospec=True, side_effect=error), \
             pytest.raises(IntegrationError) as excinfo:
            gdrive_service.open_archive()

        assert str(excinfo.value) == str(error)
        assert excinfo.value.__cause__ is error


class TestAuthenticate:

    @pytest.fixture(autouse=True)
    def _root(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("GDRIVE_TIMECARDS_ROOT", ROOT)

    @pytest.fixture
    def auth_calls(self) -> dict:
        with patch(f"{_AUTH}.get_credentials", autospec=True) as get_credentials, \
             patch(f"{_AUTH}.login", autospec=True) as login, \
             patch(f"{_AUTH}.get_service", autospec=True) as get_service, \
             patch("workmain.services.gdrive_service.GDriveClient", autospec=True) as client_cls:
            client_cls.return_value.ensure_period_structure.return_value = dict(FOLDER_IDS)
            yield {
                "get_credentials": get_credentials, "login": login,
                "get_service": get_service, "client_cls": client_cls,
            }

    def test_without_gdrive_timecards_root_raises_before_any_auth_call(
        self, monkeypatch: pytest.MonkeyPatch, auth_calls: dict
    ) -> None:
        monkeypatch.delenv("GDRIVE_TIMECARDS_ROOT")

        with pytest.raises(ServiceValidationError, match="GDRIVE_TIMECARDS_ROOT"):
            gdrive_service.authenticate(reauth=False)

        auth_calls["get_credentials"].assert_not_called()
        auth_calls["login"].assert_not_called()

    def test_a_usable_token_returns_already_authenticated_without_logging_in(
        self, auth_calls: dict
    ) -> None:
        result = gdrive_service.authenticate(reauth=False)

        assert (result.auth.outcome, result.auth.period) == ("already authenticated", None)
        assert (result.folders.rows, result.filters) == ((), ())
        auth_calls["login"].assert_not_called()
        auth_calls["client_cls"].assert_not_called()

    def test_a_failure_a_login_fixes_logs_in_and_verifies_the_months_folders(
        self, auth_calls: dict
    ) -> None:
        auth_calls["get_credentials"].side_effect = gdrive_auth.GDriveAuthError("revoked")
        period = date.today().strftime("%Y%m")

        result = gdrive_service.authenticate(reauth=False)

        auth_calls["login"].assert_called_once_with()
        auth_calls["client_cls"].assert_called_once_with(auth_calls["get_service"].return_value)
        auth_calls["client_cls"].return_value.ensure_period_structure.assert_called_once_with(
            period
        )
        assert (result.auth.outcome, result.auth.period) == ("logged in", period)
        assert [(r.period, r.name, r.folder_id) for r in result.folders.rows] == [
            (period, name, folder_id) for name, folder_id in FOLDER_IDS.items()
        ]

    def test_reauth_logs_in_without_reading_the_saved_token(self, auth_calls: dict) -> None:
        result = gdrive_service.authenticate(reauth=True)

        auth_calls["get_credentials"].assert_not_called()
        auth_calls["login"].assert_called_once_with()
        assert result.auth.outcome == "logged in"

    @pytest.mark.parametrize(
        ("error", "raised"),
        [
            (gdrive_auth.GDriveNotConfiguredError("credentials not found"), ServiceValidationError),
            (gdrive_auth.GDriveUnreachableError("Google could not be reached"), IntegrationError),
        ],
        ids=["not_configured", "unreachable"],
    )
    def test_a_failure_a_login_cannot_fix_raises_without_logging_in(
        self, auth_calls: dict, error: Exception, raised: type
    ) -> None:
        auth_calls["get_credentials"].side_effect = error

        with pytest.raises(raised) as excinfo:
            gdrive_service.authenticate(reauth=False)

        assert type(excinfo.value) is raised
        assert excinfo.value.__cause__ is error
        auth_calls["login"].assert_not_called()

    @pytest.mark.parametrize(
        ("error", "raised"),
        [
            (gdrive_auth.GDriveNotConfiguredError("credentials not found"), ServiceValidationError),
            (gdrive_auth.GDriveAuthError("No sign-in arrived"), IntegrationError),
        ],
        ids=["not_configured", "login_failed"],
    )
    def test_a_failed_login_raises_without_building_the_client(
        self, auth_calls: dict, error: Exception, raised: type
    ) -> None:
        auth_calls["login"].side_effect = error

        with pytest.raises(raised) as excinfo:
            gdrive_service.authenticate(reauth=True)

        assert type(excinfo.value) is raised
        assert str(excinfo.value) == str(error)
        auth_calls["client_cls"].assert_not_called()

    def test_a_drive_error_verifying_the_folders_raises_integration_error(
        self, auth_calls: dict
    ) -> None:
        auth_calls["client_cls"].return_value.ensure_period_structure.side_effect = (
            GDriveClientError("zqv folder error")
        )

        with pytest.raises(IntegrationError, match="zqv folder error"):
            gdrive_service.authenticate(reauth=True)


class TestLoadAuth:

    @pytest.fixture(autouse=True)
    def _paths(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("GDRIVE_TIMECARDS_ROOT", ROOT)
        monkeypatch.setattr(gdrive_auth, "TOKEN_PATH", tmp_path / "token.json")

    def test_credentials_returned_is_authenticated(self, tmp_path: Path) -> None:
        with patch(f"{_AUTH}.get_credentials", autospec=True):
            state = gdrive_service.load_auth()

        assert state == DriveAuthState(
            authenticated=True, reason=None, next_step=None, root_name=ROOT,
            token_path=str(tmp_path / "token.json"),
        )

    def test_without_gdrive_timecards_root_the_root_name_is_none(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("GDRIVE_TIMECARDS_ROOT")

        with patch(f"{_AUTH}.get_credentials", autospec=True):
            assert gdrive_service.load_auth().root_name is None

    @pytest.mark.parametrize(
        ("error", "next_step"),
        [
            (gdrive_auth.GDriveAuthError("revoked. Run: workmain gdocs auth"),
             "Run: workmain gdocs auth"),
            (gdrive_auth.GDriveNotConfiguredError("credentials not found"), None),
            (gdrive_auth.GDriveUnreachableError("Google could not be reached"), None),
        ],
        ids=["login_fixes_it", "not_configured", "unreachable"],
    )
    def test_an_auth_failure_is_not_authenticated_with_its_reason_and_raises_nothing(
        self, tmp_path: Path, error: Exception, next_step: str | None
    ) -> None:
        with patch(f"{_AUTH}.get_credentials", autospec=True, side_effect=error):
            state = gdrive_service.load_auth()

        assert state == DriveAuthState(
            authenticated=False, reason=str(error), next_step=next_step, root_name=ROOT,
            token_path=str(tmp_path / "token.json"),
        )
