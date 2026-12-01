"""
Tests for the Google Drive integration.

Covers GDriveRepository (DB layer), cache.py (folder ID cache),
_format_notes_markdown (§3.8 notes formatter), the gdocs upload all dry-run
path (CLI), auth.py's credential load and login (TestGDriveAuth), and the
gdocs auth command and the upload commands' auth check (TestGDocsAuthCommand).

All Drive API calls are mocked — no real Drive operations in this suite.
"""

import json
import os
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, create_autospec, patch

import pytest
from click.testing import CliRunner
from google.auth.exceptions import RefreshError, TransportError
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from oauthlib.oauth2.rfc6749.errors import AccessDeniedError
from sqlalchemy.orm import Session

from workmain.cli.commands.gdocs import _format_notes_markdown, _record_upload, gdocs
from workmain.database.connection import DatabaseConnection
from workmain.database.models import GDriveUpload
from workmain.database.repositories.gdrive_repository import GDriveRepository
from workmain.integrations.gdrive import auth as gdrive_auth

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_upload(session, **kwargs) -> GDriveUpload:
    """Insert a GDriveUpload test record via the repository."""
    repo = GDriveRepository(session)
    defaults = dict(
        local_path="/staging/notes/Daily_Notes_20260309.md",
        drive_file_id="test-drive-001",
        drive_folder_id="test-folder-001",
        filename="Daily_Notes_20260309.md",
        upload_type="notes",
        upload_date=date(2026, 3, 9),
    )
    defaults.update(kwargs)
    return repo.record_upload(**defaults)


class _MockNote:
    """Minimal Note-like object for markdown formatter tests."""
    def __init__(self, content: str, tags: list, created_at: datetime):
        self.content   = content
        self.tags      = tags
        self.created_at = created_at


# ---------------------------------------------------------------------------
# Test 1 — record_upload stores correctly
# ---------------------------------------------------------------------------

class TestGDriveRepository:

    def test_01_record_upload(self, db_session):
        """record_upload() persists all fields and returns a GDriveUpload."""
        repo = GDriveRepository(db_session)
        record = repo.record_upload(
            local_path="/staging/notes/Daily_Notes_20260309.md",
            drive_file_id="test-drive-001",
            drive_folder_id="test-folder-001",
            filename="Daily_Notes_20260309.md",
            upload_type="notes",
            upload_date=date(2026, 3, 9),
        )

        assert record.id is not None
        assert record.local_path == "/staging/notes/Daily_Notes_20260309.md"
        assert record.drive_file_id == "test-drive-001"
        assert record.drive_folder_id == "test-folder-001"
        assert record.filename == "Daily_Notes_20260309.md"
        assert record.upload_type == "notes"
        assert record.upload_date == date(2026, 3, 9)
        assert record.created_at is not None

    # -----------------------------------------------------------------------
    # Test 2 — already_uploaded returns True
    # -----------------------------------------------------------------------

    def test_02_already_uploaded_true(self, db_session):
        """already_uploaded() returns True when a matching record exists."""
        _make_upload(db_session,
                     filename="Daily_Notes_20260309.md",
                     upload_type="notes",
                     upload_date=date(2026, 3, 9))

        repo = GDriveRepository(db_session)
        assert repo.already_uploaded("Daily_Notes_20260309.md", date(2026, 3, 9), "notes") is True

    # -----------------------------------------------------------------------
    # Test 3 — already_uploaded returns False
    # -----------------------------------------------------------------------

    def test_03_already_uploaded_false(self, db_session):
        """already_uploaded() returns False when no matching record exists."""
        repo = GDriveRepository(db_session)
        assert repo.already_uploaded("Daily_Notes_20991231.md", date(2099, 12, 31), "notes") is False

    # -----------------------------------------------------------------------
    # Test 4 — get_uploads_for_date
    # -----------------------------------------------------------------------

    def test_04_get_uploads_for_date(self, db_session):
        """get_uploads_for_date() returns all records for the target date."""
        target = date(2026, 1, 1)
        other  = date(2025, 12, 31)

        _make_upload(db_session, filename="Daily_Notes_20260101.md",
                     upload_type="notes", upload_date=target)
        _make_upload(db_session, filename="daily_internal_2026-01-01.md",
                     drive_file_id="test-drive-002",
                     upload_type="report", upload_date=target)
        _make_upload(db_session, filename="Daily_Notes_20251231.md",
                     drive_file_id="test-drive-003",
                     upload_type="notes", upload_date=other)

        repo = GDriveRepository(db_session)
        results = repo.get_uploads_for_date(target)

        assert len(results) == 2
        assert all(r.upload_date == target for r in results)
        upload_types = {r.upload_type for r in results}
        assert upload_types == {"notes", "report"}


# ---------------------------------------------------------------------------
# Tests 5–6 — cache.py
# ---------------------------------------------------------------------------

class TestGDriveCache:

    def test_05_cache_set_get(self, tmp_path):
        """set_folder_id / get_folder_id round-trip via a temp cache file."""
        import workmain.integrations.gdrive.cache as cache_module
        orig_path = cache_module.CACHE_PATH
        cache_module.CACHE_PATH = tmp_path / "cache.json"

        try:
            cache_module.set_folder_id("202603", None, "root-id-abc")
            cache_module.set_folder_id("202603", "Raw_Notes", "raw-notes-id")
            cache_module.set_folder_id("202603", "Reports",   "reports-id")
            cache_module.set_folder_id("202603", "Clockify",  "clockify-id")

            assert cache_module.get_folder_id("202603", None)        == "root-id-abc"
            assert cache_module.get_folder_id("202603", "Raw_Notes") == "raw-notes-id"
            assert cache_module.get_folder_id("202603", "Reports")   == "reports-id"
            assert cache_module.get_folder_id("202603", "Clockify")  == "clockify-id"
        finally:
            cache_module.CACHE_PATH = orig_path

    def test_06_cache_missing_key(self, tmp_path):
        """get_folder_id returns None for a period/subfolder not in cache."""
        import workmain.integrations.gdrive.cache as cache_module
        orig_path = cache_module.CACHE_PATH
        cache_module.CACHE_PATH = tmp_path / "cache_empty.json"

        try:
            assert cache_module.get_folder_id("202612", None)        is None
            assert cache_module.get_folder_id("202612", "Raw_Notes") is None
        finally:
            cache_module.CACHE_PATH = orig_path


# ---------------------------------------------------------------------------
# Tests 7–9 — _format_notes_markdown
# ---------------------------------------------------------------------------

class TestNotesMarkdown:

    def test_07_notes_markdown_format(self):
        """Notes render with correct header, tag brackets, and 24-hour time."""
        notes = [
            _MockNote("Finished the spec review.",
                      ["internal-only"],
                      datetime(2026, 3, 9, 9, 30)),
            _MockNote("Kicked off implementation.",
                      ["carry-forward"],
                      datetime(2026, 3, 9, 14, 5)),
        ]
        target = date(2026, 3, 9)
        md = _format_notes_markdown(notes, target)

        assert "# Daily Notes — 2026-03-09" in md
        assert "## [internal-only] 09:30" in md
        assert "Finished the spec review." in md
        assert "## [carry-forward] 14:05" in md
        assert "Kicked off implementation." in md
        assert "*Generated by WorkmAIn on" in md

    def test_08_notes_markdown_empty(self):
        """Empty note list still produces valid markdown with header and footer."""
        md = _format_notes_markdown([], date(2026, 3, 9))

        assert "# Daily Notes — 2026-03-09" in md
        assert "*Generated by WorkmAIn on" in md
        # No note sections should be present
        assert "## [" not in md

    def test_09_notes_markdown_multi_tag(self):
        """Multiple tags are rendered as space-separated brackets."""
        notes = [
            _MockNote("Blocker still open.",
                      ["internal-only", "carry-forward", "blocker"],
                      datetime(2026, 3, 9, 11, 0)),
        ]
        md = _format_notes_markdown(notes, date(2026, 3, 9))

        assert "## [internal-only] [carry-forward] [blocker] 11:00" in md
        assert "Blocker still open." in md

    def test_09b_notes_markdown_no_tags_defaults_internal(self):
        """Note with empty tags list renders as [internal-only]."""
        notes = [
            _MockNote("Quick observation.", [], datetime(2026, 3, 9, 16, 45)),
        ]
        md = _format_notes_markdown(notes, date(2026, 3, 9))
        assert "## [internal-only] 16:45" in md


# ---------------------------------------------------------------------------
# Test 10 — upload-all --dry-run (CLI, all Drive API mocked)
# ---------------------------------------------------------------------------

class TestGDocsCLI:

    @pytest.mark.xfail(reason="#207")
    def test_10_upload_all_dry_run(self):
        """
        upload all --dry-run prints correct output and makes no DB writes.
        Drive API and auth are fully mocked.
        """
        runner = CliRunner()

        with patch("workmain.cli.commands.gdocs.is_authenticated", return_value=True), \
             patch("workmain.cli.commands.gdocs.os.environ.get",
                   side_effect=lambda k, d="": "Timecards" if k == "GDRIVE_TIMECARDS_ROOT" else d), \
             patch("workmain.cli.commands.gdocs.get_db") as mock_db:

            # mock_db should not be called in dry-run for upload-notes
            # (upload-report and upload-clockify dry-run also skip DB)
            mock_session = MagicMock()
            mock_db.return_value.session_scope.return_value.__enter__.return_value = mock_session

            result = runner.invoke(gdocs, ["upload", "all", "--dry-run",
                                           "--date", "20260309"])

        assert result.exit_code == 0, f"exit_code={result.exit_code}\n{result.output}"
        assert "DRY RUN" in result.output
        assert "Daily_Notes_20260309.md" in result.output
        assert "daily_internal_2026-03-09.md" in result.output
        assert "Clockify_20260309.pdf" in result.output
        # No real DB writes — record_upload should not have been called
        assert not mock_session.add.called


# ---------------------------------------------------------------------------
# Outside-action record: a Drive upload's record commits in its own scope (#96)
# ---------------------------------------------------------------------------

class TestDriveUploadRecord:

    def test_t18_record_is_written_in_a_record_scope(self, db_session: Session) -> None:
        with patch.object(
            DatabaseConnection, 'record_scope', autospec=True,
            side_effect=DatabaseConnection.record_scope,
        ) as spy:
            _record_upload(
                Path("/staging/notes/Sentinel_96.md"), "sentinel-drive-id", "folder-id",
                "Sentinel_96.md", "notes", date(2099, 6, 1),
            )
        spy.assert_called_once()

        rows = db_session.query(GDriveUpload).filter(
            GDriveUpload.drive_file_id == "sentinel-drive-id"
        ).all()
        assert len(rows) == 1

    def _upload_notes(self, tmp_path, monkeypatch, args):
        monkeypatch.setenv("GDRIVE_TIMECARDS_ROOT", "Timecards")
        client = MagicMock()
        client.ensure_period_structure.return_value = {
            "Raw_Notes": "f1", "Reports": "f2", "Clockify": "f3",
        }
        client.upload_file.return_value = "sentinel-failed-record-id"
        runner = CliRunner(mix_stderr=False)
        with patch("workmain.cli.commands.gdocs._require_auth"), \
             patch("workmain.cli.commands.gdocs._get_client", return_value=client), \
             patch("workmain.cli.commands.gdocs._STAGING_NOTES", tmp_path), \
             patch("workmain.cli.commands.gdocs._STAGING_REPORTS", tmp_path), \
             patch("workmain.cli.commands.gdocs._STAGING_CLOCKIFY", tmp_path), \
             patch.object(GDriveRepository, "record_upload",
                          side_effect=RuntimeError("record insert failed")):
            return runner.invoke(gdocs, args)

    def test_t23_failed_record_is_reported_and_does_not_change_the_exit(
        self, tmp_path, monkeypatch, db_session
    ):
        result = self._upload_notes(
            tmp_path, monkeypatch, ["upload", "notes", "--date", "20990601", "--force"]
        )

        assert result.exit_code == 0, result.output
        assert "sentinel-failed-record-id" in result.stderr

    def test_t28_upload_all_exits_zero_and_names_the_file_id(
        self, tmp_path, monkeypatch, db_session
    ):
        result = self._upload_notes(
            tmp_path, monkeypatch, ["upload", "all", "--date", "20990601", "--force"]
        )

        assert result.exit_code == 0, result.output
        assert "sentinel-failed-record-id" in result.stderr
        assert "✓ Notes" in result.stdout


# ---------------------------------------------------------------------------
# Drive authentication: get_credentials() and login()
# ---------------------------------------------------------------------------

_INVENTED_CLIENT_SECRETS = {
    "installed": {
        "client_id": "invented-client.apps.example.invalid",
        "client_secret": "invented-client-secret",
        "auth_uri": "https://accounts.example.invalid/o/oauth2/auth",
        "token_uri": "https://oauth2.example.invalid/token",
        "redirect_uris": ["http://localhost"],
    }
}


def _patch_auth_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, client_secrets: bool = True
) -> Path:
    """
    Point CREDENTIALS_PATH and TOKEN_PATH under tmp_path; return TOKEN_PATH.

    TOKEN_PATH sits in a directory that does not exist yet, so a write has to
    create it. The client secrets file is the invented one above.
    """
    credentials_path = tmp_path / "credentials.json"
    token_path = tmp_path / "gdrive" / "token.json"
    if client_secrets:
        credentials_path.write_text(json.dumps(_INVENTED_CLIENT_SECRETS))
    monkeypatch.setattr(gdrive_auth, "CREDENTIALS_PATH", credentials_path)
    monkeypatch.setattr(gdrive_auth, "TOKEN_PATH", token_path)
    return token_path


def _seed_token(token_path: Path, *, refresh_token: str | None) -> None:
    """Write an expired authorized-user token file, with every key google-auth requires."""
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(json.dumps({
        "token": "invented-expired-access-token",
        "refresh_token": refresh_token,
        "token_uri": "https://oauth2.example.invalid/token",
        "client_id": "invented-client.apps.example.invalid",
        "client_secret": "invented-client-secret",
        "scopes": gdrive_auth.SCOPES,
        "expiry": "2000-01-01T00:00:00Z",
    }))


def _autospec_flow(flow_cls: MagicMock) -> MagicMock:
    """Make the patched class's from_client_secrets_file return an autospecced flow."""
    flow = create_autospec(InstalledAppFlow, instance=True)
    flow_cls.from_client_secrets_file.return_value = flow
    return flow


@contextmanager
def _spy_token_writes(token_path: Path) -> Iterator[list[tuple]]:
    """
    Record how TOKEN_PATH is opened, narrowed and chmodded, through the real calls.

    Each event is ("open", flags, mode), ("fchmod", mode, size of the file at
    that moment) or ("chmod", path).
    """
    events: list[tuple] = []
    real_open, real_fchmod, real_chmod = os.open, os.fchmod, os.chmod

    def open_spy(path, flags, mode=0o777, *args, **kwargs):  # noqa: ANN001, ANN002, ANN003, ANN202
        if Path(path) == token_path:
            events.append(("open", flags, mode))
        return real_open(path, flags, mode, *args, **kwargs)

    def fchmod_spy(fd, mode):  # noqa: ANN001, ANN202
        events.append(("fchmod", mode, os.fstat(fd).st_size))
        return real_fchmod(fd, mode)

    real_path_chmod = Path.chmod

    def chmod_spy(path, *args, **kwargs):  # noqa: ANN001, ANN002, ANN003, ANN202
        events.append(("chmod", path))
        return real_chmod(path, *args, **kwargs)

    def path_chmod_spy(self, *args, **kwargs):  # noqa: ANN001, ANN002, ANN003, ANN202
        events.append(("chmod", self))
        return real_path_chmod(self, *args, **kwargs)

    with patch("workmain.integrations.gdrive.auth.os.open", side_effect=open_spy), \
         patch("workmain.integrations.gdrive.auth.os.fchmod", side_effect=fchmod_spy), \
         patch("os.chmod", side_effect=chmod_spy), \
         patch("pathlib.Path.chmod", autospec=True, side_effect=path_chmod_spy):
        yield events


class TestGDriveAuth:

    def test_login_runs_the_loopback_flow_and_creates_the_token_at_600(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        token_path = _patch_auth_paths(tmp_path, monkeypatch)
        new_creds = Credentials(
            token="invented-access-token",
            refresh_token="invented-refresh-token",
            token_uri="https://oauth2.example.invalid/token",
            client_id="invented-client.apps.example.invalid",
            client_secret="invented-client-secret",
            scopes=gdrive_auth.SCOPES,
        )

        old_umask = os.umask(0o022)
        try:
            with patch("workmain.integrations.gdrive.auth.InstalledAppFlow",
                       autospec=True) as flow_cls, \
                 _spy_token_writes(token_path) as events:
                flow = _autospec_flow(flow_cls)
                flow.run_local_server.return_value = new_creds
                returned = gdrive_auth.login()
        finally:
            os.umask(old_umask)

        assert returned is new_creds
        call = flow.run_local_server.call_args
        assert call.kwargs["open_browser"] is False
        assert call.kwargs["port"] == 0
        assert call.kwargs["timeout_seconds"] == gdrive_auth.LOGIN_TIMEOUT_SECONDS
        assert "{url}" in call.kwargs["authorization_prompt_message"]
        saved = json.loads(token_path.read_text())
        assert saved["token"] == "invented-access-token"
        assert saved["refresh_token"] == "invented-refresh-token"
        assert stat.S_IMODE(token_path.stat().st_mode) == 0o600
        opens = [e for e in events if e[0] == "open"]
        assert len(opens) == 1
        assert opens[0][1] & os.O_CREAT
        assert opens[0][2] == 0o600
        assert ("fchmod", 0o600, 0) in events
        assert [e for e in events if e[0] == "chmod"] == []

    def test_login_with_no_sign_in_times_out_with_gdrive_auth_error_and_no_token(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        token_path = _patch_auth_paths(tmp_path, monkeypatch)
        monkeypatch.setattr(gdrive_auth, "LOGIN_TIMEOUT_SECONDS", 0.2)

        with pytest.raises(gdrive_auth.GDriveAuthError):
            gdrive_auth.login()

        assert not token_path.exists()

    def test_login_refused_by_google_raises_gdrive_auth_error_and_keeps_the_token(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        token_path = _patch_auth_paths(tmp_path, monkeypatch)
        _seed_token(token_path, refresh_token="invented-refresh-token")
        seeded = token_path.read_bytes()

        with patch("workmain.integrations.gdrive.auth.InstalledAppFlow",
                   autospec=True) as flow_cls:
            flow = _autospec_flow(flow_cls)
            flow.run_local_server.side_effect = AccessDeniedError()
            with pytest.raises(gdrive_auth.GDriveAuthError):
                gdrive_auth.login()

        assert token_path.read_bytes() == seeded

    def test_login_without_client_secrets_raises_before_building_a_flow(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _patch_auth_paths(tmp_path, monkeypatch, client_secrets=False)

        with patch("workmain.integrations.gdrive.auth.InstalledAppFlow",
                   autospec=True) as flow_cls:
            with pytest.raises(gdrive_auth.GDriveAuthError):
                gdrive_auth.login()

        flow_cls.from_client_secrets_file.assert_not_called()

    @pytest.mark.parametrize("token_file", ["missing", "expired_without_refresh_token"])
    def test_get_credentials_needing_a_login_raises_and_never_logs_in(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, token_file: str
    ) -> None:
        token_path = _patch_auth_paths(tmp_path, monkeypatch)
        if token_file == "expired_without_refresh_token":
            _seed_token(token_path, refresh_token=None)

        with patch("workmain.integrations.gdrive.auth.InstalledAppFlow",
                   autospec=True) as flow_cls:
            with pytest.raises(gdrive_auth.GDriveAuthError) as excinfo:
                gdrive_auth.get_credentials()

        assert "workmain gdocs auth" in str(excinfo.value)
        assert flow_cls.mock_calls == []

    def test_get_credentials_refreshes_an_expired_token_and_narrows_the_file_to_600(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        token_path = _patch_auth_paths(tmp_path, monkeypatch)
        _seed_token(token_path, refresh_token="invented-refresh-token")
        token_path.chmod(0o644)
        new_expiry = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1)

        def fake_refresh(creds: Credentials, request: object) -> None:
            creds.token = "invented-refreshed-access-token"
            creds.expiry = new_expiry

        with patch("workmain.integrations.gdrive.auth.InstalledAppFlow",
                   autospec=True) as flow_cls, \
             patch.object(Credentials, "refresh", autospec=True, side_effect=fake_refresh), \
             _spy_token_writes(token_path) as events:
            returned = gdrive_auth.get_credentials()

        assert returned.token == "invented-refreshed-access-token"
        assert returned.valid
        saved = json.loads(token_path.read_text())
        assert saved["token"] == "invented-refreshed-access-token"
        assert saved["refresh_token"] == "invented-refresh-token"
        assert stat.S_IMODE(token_path.stat().st_mode) == 0o600
        assert ("fchmod", 0o600, 0) in events
        assert [e for e in events if e[0] == "chmod"] == []
        assert flow_cls.mock_calls == []

    @pytest.mark.parametrize(
        "content",
        ["{not json", json.dumps({"token": "invented-access-token"})],
        ids=["unparseable", "missing_required_keys"],
    )
    def test_get_credentials_with_an_unloadable_token_raises_gdrive_auth_error_naming_gdocs_auth(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, content: str
    ) -> None:
        token_path = _patch_auth_paths(tmp_path, monkeypatch)
        token_path.parent.mkdir(parents=True)
        token_path.write_text(content)

        with pytest.raises(gdrive_auth.GDriveAuthError) as excinfo:
            gdrive_auth.get_credentials()

        assert type(excinfo.value) is gdrive_auth.GDriveAuthError
        assert isinstance(excinfo.value.__cause__, ValueError)
        assert "workmain gdocs auth" in str(excinfo.value)
        assert token_path.read_text() == content

    def test_get_credentials_with_a_refresh_google_refuses_raises_gdrive_auth_error_naming_gdocs_auth(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        token_path = _patch_auth_paths(tmp_path, monkeypatch)
        _seed_token(token_path, refresh_token="invented-refresh-token")
        seeded = token_path.read_bytes()
        refused = RefreshError(
            "invalid_grant: Token has been expired or revoked.",
            {"error": "invalid_grant"},
            retryable=False,
        )

        with patch.object(Credentials, "refresh", autospec=True, side_effect=refused):
            with pytest.raises(gdrive_auth.GDriveAuthError) as excinfo:
                gdrive_auth.get_credentials()

        assert type(excinfo.value) is gdrive_auth.GDriveAuthError
        assert excinfo.value.__cause__ is refused
        assert "workmain gdocs auth" in str(excinfo.value)
        assert token_path.read_bytes() == seeded

    def test_get_credentials_with_a_refresh_that_cannot_reach_google_raises_unreachable(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        token_path = _patch_auth_paths(tmp_path, monkeypatch)
        _seed_token(token_path, refresh_token="invented-refresh-token")
        seeded = token_path.read_bytes()
        unreachable = TransportError("invented connection refused")

        with patch.object(Credentials, "refresh", autospec=True, side_effect=unreachable):
            with pytest.raises(gdrive_auth.GDriveUnreachableError) as excinfo:
                gdrive_auth.get_credentials()

        assert excinfo.value.__cause__ is unreachable
        assert "invented connection refused" in str(excinfo.value)
        assert "gdocs auth" not in str(excinfo.value)
        assert token_path.read_bytes() == seeded

    def test_get_credentials_with_a_retryable_refresh_error_raises_unreachable(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        token_path = _patch_auth_paths(tmp_path, monkeypatch)
        _seed_token(token_path, refresh_token="invented-refresh-token")
        seeded = token_path.read_bytes()
        unavailable = RefreshError(
            "temporarily_unavailable: invented outage",
            {"error": "temporarily_unavailable"},
            retryable=True,
        )

        with patch.object(Credentials, "refresh", autospec=True, side_effect=unavailable):
            with pytest.raises(gdrive_auth.GDriveUnreachableError) as excinfo:
                gdrive_auth.get_credentials()

        assert excinfo.value.__cause__ is unavailable
        assert "invented outage" in str(excinfo.value)
        assert "gdocs auth" not in str(excinfo.value)
        assert token_path.read_bytes() == seeded

    def test_get_credentials_without_client_secrets_raises_gdrive_not_configured_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        token_path = _patch_auth_paths(tmp_path, monkeypatch, client_secrets=False)
        _seed_token(token_path, refresh_token="invented-refresh-token")

        with pytest.raises(gdrive_auth.GDriveNotConfiguredError) as excinfo:
            gdrive_auth.get_credentials()

        assert isinstance(excinfo.value, gdrive_auth.GDriveAuthError)
        assert str(gdrive_auth.CREDENTIALS_PATH) in str(excinfo.value)


# ---------------------------------------------------------------------------
# gdocs auth, and the upload commands' auth check
# ---------------------------------------------------------------------------

class TestGDocsAuthCommand:

    @pytest.mark.parametrize("subcommand", ["notes", "report", "clockify", "all"])
    def test_upload_without_a_token_exits_1_at_the_auth_check_and_never_logs_in(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, subcommand: str
    ) -> None:
        monkeypatch.setenv("GDRIVE_TIMECARDS_ROOT", "InventedTimecards")
        _patch_auth_paths(tmp_path, monkeypatch)

        with patch("workmain.integrations.gdrive.auth.InstalledAppFlow",
                   autospec=True) as flow_cls:
            result = CliRunner().invoke(gdocs, ["upload", subcommand])

        assert result.exit_code == 1, result.output
        assert isinstance(result.exception, SystemExit)
        assert flow_cls.mock_calls == []

    def test_auth_with_a_valid_token_returns_early_without_logging_in(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("GDRIVE_TIMECARDS_ROOT", "InventedTimecards")

        with patch("workmain.cli.commands.gdocs.is_authenticated", return_value=True), \
             patch("workmain.cli.commands.gdocs.login") as login, \
             patch("workmain.cli.commands.gdocs.get_service") as get_service, \
             patch("workmain.cli.commands.gdocs.GDriveClient"):
            result = CliRunner().invoke(gdocs, ["auth"])

        assert result.exit_code == 0, result.output
        login.assert_not_called()
        get_service.assert_not_called()

    @pytest.mark.parametrize(
        ("args", "token_valid"),
        [(["auth", "--reauth"], True), (["auth"], False)],
        ids=["reauth_with_a_valid_token", "no_valid_token"],
    )
    def test_auth_logs_in_then_builds_the_service(
        self, monkeypatch: pytest.MonkeyPatch, args: list[str], token_valid: bool
    ) -> None:
        monkeypatch.setenv("GDRIVE_TIMECARDS_ROOT", "InventedTimecards")
        calls = MagicMock()

        with patch("workmain.cli.commands.gdocs.is_authenticated", return_value=token_valid), \
             patch("workmain.cli.commands.gdocs.login") as login, \
             patch("workmain.cli.commands.gdocs.get_service") as get_service, \
             patch("workmain.cli.commands.gdocs.GDriveClient") as client_cls:
            client_cls.return_value.ensure_period_structure.return_value = {}
            calls.attach_mock(login, "login")
            calls.attach_mock(get_service, "get_service")
            result = CliRunner().invoke(gdocs, args)

        assert result.exit_code == 0, result.output
        login.assert_called_once_with()
        get_service.assert_called_once_with()
        assert [c[0] for c in calls.mock_calls] == ["login", "get_service"]

    def test_auth_reauth_with_a_failed_login_exits_1_without_building_the_service(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("GDRIVE_TIMECARDS_ROOT", "InventedTimecards")

        with patch("workmain.cli.commands.gdocs.is_authenticated", return_value=True), \
             patch("workmain.cli.commands.gdocs.login",
                   side_effect=gdrive_auth.GDriveAuthError("invented failure")), \
             patch("workmain.cli.commands.gdocs.get_service") as get_service, \
             patch("workmain.cli.commands.gdocs.GDriveClient") as client_cls:
            result = CliRunner().invoke(gdocs, ["auth", "--reauth"])

        assert result.exit_code == 1, result.output
        assert isinstance(result.exception, SystemExit)
        get_service.assert_not_called()
        client_cls.assert_not_called()
