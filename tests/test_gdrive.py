"""
Tests for the Google Drive integration.

Covers GDriveRepository (DB layer), cache.py (folder ID cache), auth.py's
credential load and login (TestGDriveAuth), and the six gdocs commands end to
end: one test per path, run through CliRunner against the test database with
the recording renderer. The command tests replace Drive at GDriveClient, the
login at InstalledAppFlow and Google's refusal at Credentials.refresh, and
nothing between the command and the use case. Every path the auth and cache
code reads is under tmp_path, never the real ~/.workmain/.

All Drive API calls are mocked — no real Drive operations in this suite.
"""

import json
import os
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, NonCallableMagicMock, create_autospec, patch

import pytest
from click.testing import CliRunner
from google.auth.exceptions import RefreshError, TransportError
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from oauthlib.oauth2.rfc6749.errors import AccessDeniedError
from sqlalchemy.orm import Session

from workmain.cli.commands.gdocs import AUTH, STATUS, UPLOAD, UPLOAD_ALL, gdocs
from workmain.database.models import GDriveUpload
from workmain.database.repositories.gdrive_repository import GDriveRepository
from workmain.database.repositories.notes_repo import NotesRepository
from workmain.integrations.gdrive import auth as gdrive_auth
from workmain.integrations.gdrive import cache as folder_cache
from workmain.services import clockify_service, gdrive_service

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


def _seed_token(
    token_path: Path, *, refresh_token: str | None, expiry: str = "2000-01-01T00:00:00Z"
) -> None:
    """Write an authorized-user token file, with every key google-auth requires; expired by default."""
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(json.dumps({
        "token": "invented-expired-access-token",
        "refresh_token": refresh_token,
        "token_uri": "https://oauth2.example.invalid/token",
        "client_id": "invented-client.apps.example.invalid",
        "client_secret": "invented-client-secret",
        "scopes": gdrive_auth.SCOPES,
        "expiry": expiry,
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

    def test_login_prompt_formats_with_url_alone_and_names_the_wait(self) -> None:
        prompt = gdrive_auth._LOGIN_PROMPT.format(url="https://accounts.example.invalid/zqv")

        assert "https://accounts.example.invalid/zqv" in prompt
        assert f"{gdrive_auth.LOGIN_TIMEOUT_SECONDS // 60} minutes" in prompt


# ---------------------------------------------------------------------------
# The gdocs commands, end to end
# ---------------------------------------------------------------------------

ROOT = "ZqvTimecards"
DAY = date(2099, 1, 2)
DAY_ARG = "20990102"
VALID_EXPIRY = "2999-01-01T00:00:00Z"
FOLDER_IDS = {"root": "zqv-month", "Raw_Notes": "zqv-notes", "Reports": "zqv-reports",
              "Clockify": "zqv-clockify"}
FILENAMES = {
    "notes": "Daily_Notes_20990102.md",
    "report": "daily_internal_2099-01-02.md",
    "clockify": "Clockify_20990102.pdf",
}
SUBFOLDERS = {"notes": "Raw_Notes", "report": "Reports", "clockify": "Clockify"}
MIME_TYPES = {"notes": "text/markdown", "report": "text/markdown", "clockify": "application/pdf"}


class _Drive:
    """What a command test set up: the token path, staging folders and the Drive client class."""

    def __init__(self, token_path: Path, staging: Path, client_cls: MagicMock) -> None:
        self.token_path = token_path
        self.staging = staging
        self.client_cls = client_cls

    @property
    def client(self) -> NonCallableMagicMock:
        return self.client_cls.return_value

    def staging_path(self, artifact: str) -> Path:
        return self.staging / artifact / FILENAMES[artifact]

    def stage(self, artifact: str) -> Path:
        path = self.staging_path(artifact)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"zqv staged content")
        return path


@pytest.fixture
def drive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[_Drive]:
    """
    Set up a command test: auth paths, cache and staging under tmp_path, and Drive replaced.

    The token is absent; a test that needs one seeds it with _seed_token.
    GDriveClient in gdrive_service is an autospec whose instance returns
    invented folder and file ids.
    """
    token_path = _patch_auth_paths(tmp_path, monkeypatch)
    staging = tmp_path / "staging"
    monkeypatch.setattr(folder_cache, "CACHE_PATH", tmp_path / "cache.json")
    monkeypatch.setattr(gdrive_service, "NOTES_DIR", staging / "notes")
    monkeypatch.setattr(gdrive_service, "REPORTS_DIR", staging / "report")
    monkeypatch.setattr(clockify_service, "CLOCKIFY_DIR", staging / "clockify")
    monkeypatch.setenv("GDRIVE_TIMECARDS_ROOT", ROOT)
    with patch("workmain.services.gdrive_service.GDriveClient", autospec=True) as client_cls:
        client_cls.return_value.ensure_period_structure.return_value = dict(FOLDER_IDS)
        client_cls.return_value.upload_file.return_value = "zqv-new-file"
        yield _Drive(token_path, staging, client_cls)


@pytest.fixture
def signed_in(drive: _Drive) -> _Drive:
    """A command test with a valid saved token, so nothing reaches the network."""
    _seed_token(drive.token_path, refresh_token="invented-refresh-token", expiry=VALID_EXPIRY)
    return drive


def _invoke(renderer: NonCallableMagicMock, args: list[str], **kwargs: object) -> object:
    return CliRunner(mix_stderr=False).invoke(gdocs, args, obj=renderer, **kwargs)


def _uploads(db_session: Session) -> list[GDriveUpload]:
    db_session.expunge_all()
    return (
        db_session.query(GDriveUpload)
        .filter(GDriveUpload.upload_date == DAY)
        .order_by(GDriveUpload.id)
        .all()
    )


def _prepare(artifact: str, drive: _Drive, db_session: Session) -> None:
    """Make the artifact uploadable: a tagged note for notes, a staged file otherwise."""
    if artifact == "notes":
        NotesRepository(db_session).create(
            content="ZqvNote for the archive", tags=["carry-forward", "internal-only"],
            created_at=datetime(2099, 1, 2, 9, 30),
        )
    else:
        drive.stage(artifact)


def _record(db_session: Session, artifact: str) -> None:
    GDriveRepository(db_session).record_upload(
        local_path=f"/zqv/{FILENAMES[artifact]}", drive_file_id="zqv-old-file",
        drive_folder_id="zqv-old-folder", filename=FILENAMES[artifact], upload_type=artifact,
        upload_date=DAY,
    )


def _rendered(renderer: NonCallableMagicMock) -> list[tuple]:
    """The renderer's report and warning calls, in order, as (name, view or text, result)."""
    calls = []
    for name, args, kwargs in renderer.mock_calls:
        if name == "report":
            calls.append(("report", args[0], args[1], kwargs.get("dry_run", False)))
        elif name == "warning":
            calls.append(("warning", args[0], kwargs.get("stderr", False)))
    return calls


@pytest.mark.parametrize("artifact", ["notes", "report", "clockify"])
class TestGDocsUploadCommand:

    def test_with_no_flag_and_no_record_uploads_records_and_renders(
        self, signed_in: _Drive, db_session: Session, recording_renderer: NonCallableMagicMock,
        artifact: str,
    ) -> None:
        _prepare(artifact, signed_in, db_session)

        result = _invoke(recording_renderer, ["upload", artifact, "--date", DAY_ARG])

        assert result.exit_code == 0, result.stderr
        local_path = signed_in.staging_path(artifact)
        signed_in.client.ensure_period_structure.assert_called_once_with("209901")
        signed_in.client.upload_file.assert_called_once_with(
            local_path=local_path, folder_id=FOLDER_IDS[SUBFOLDERS[artifact]],
            filename=FILENAMES[artifact], mime_type=MIME_TYPES[artifact],
        )
        recording_renderer.report.assert_called_once()
        view, rendered = recording_renderer.report.call_args.args
        assert view is UPLOAD
        assert recording_renderer.report.call_args.kwargs == {"dry_run": False}
        assert (rendered.upload.outcome, rendered.upload.drive_file_id) == (
            "uploaded", "zqv-new-file",
        )
        assert rendered.upload.destination == f"{ROOT}/209901/{SUBFOLDERS[artifact]}/"
        assert rendered.warnings == ()
        assert [
            (r.filename, r.upload_type, r.drive_file_id, r.drive_folder_id, r.local_path)
            for r in _uploads(db_session)
        ] == [(FILENAMES[artifact], artifact, "zqv-new-file", FOLDER_IDS[SUBFOLDERS[artifact]],
               str(local_path))]
        if artifact == "notes":
            assert "## [carry-forward] [internal-only] 09:30\nZqvNote for the archive" in (
                local_path.read_text(encoding="utf-8")
            )

    def test_with_force_over_a_record_uploads_and_records_a_second_row(
        self, signed_in: _Drive, db_session: Session, recording_renderer: NonCallableMagicMock,
        artifact: str,
    ) -> None:
        _prepare(artifact, signed_in, db_session)
        _record(db_session, artifact)

        result = _invoke(recording_renderer, ["upload", artifact, "--date", DAY_ARG, "--force"])

        assert result.exit_code == 0, result.stderr
        signed_in.client.upload_file.assert_called_once()
        _, rendered = recording_renderer.report.call_args.args
        assert rendered.upload.outcome == "uploaded"
        assert [r.drive_file_id for r in _uploads(db_session)] == ["zqv-old-file", "zqv-new-file"]

    def test_with_dry_run_renders_a_dry_run_and_calls_and_writes_nothing(
        self, signed_in: _Drive, db_session: Session, recording_renderer: NonCallableMagicMock,
        artifact: str,
    ) -> None:
        _prepare(artifact, signed_in, db_session)

        result = _invoke(recording_renderer, ["upload", artifact, "--date", DAY_ARG, "--dry-run"])

        assert result.exit_code == 0, result.stderr
        view, rendered = recording_renderer.report.call_args.args
        assert view is UPLOAD
        assert recording_renderer.report.call_args.kwargs == {"dry_run": True}
        assert rendered.upload.outcome == "dry run"
        assert signed_in.client.method_calls == []
        assert _uploads(db_session) == []


class TestGDocsUploadAllCommand:

    def test_all_three_uploaded_renders_each_then_the_summary_and_exits_0(
        self, signed_in: _Drive, db_session: Session, recording_renderer: NonCallableMagicMock,
    ) -> None:
        for artifact in ("notes", "report", "clockify"):
            _prepare(artifact, signed_in, db_session)

        result = _invoke(recording_renderer, ["upload", "all", "--date", DAY_ARG])

        assert result.exit_code == 0, result.stderr
        rendered = _rendered(recording_renderer)
        assert [(c[0], c[1]) for c in rendered] == [
            ("report", UPLOAD), ("report", UPLOAD), ("report", UPLOAD), ("report", UPLOAD_ALL),
        ]
        assert [c[2].upload.artifact for c in rendered[:3]] == ["notes", "report", "clockify"]
        summary = rendered[3][2]
        assert [r.outcome for r in summary.uploads.rows] == ["uploaded"] * 3
        assert (summary.totals.uploaded, summary.error) == (3, None)
        assert sorted(r.upload_type for r in _uploads(db_session)) == [
            "clockify", "notes", "report",
        ]

    def test_a_failed_notes_record_reaches_the_renderer_with_that_attempt_and_exits_0(
        self, signed_in: _Drive, db_session: Session, recording_renderer: NonCallableMagicMock,
    ) -> None:
        for artifact in ("notes", "report", "clockify"):
            _prepare(artifact, signed_in, db_session)
        real_record = GDriveRepository.record_upload

        def record_failing_for_notes(repo: GDriveRepository, **fields: object) -> GDriveUpload:
            if fields["upload_type"] == "notes":
                raise RuntimeError("zqv record insert failed")
            return real_record(repo, **fields)

        with patch.object(GDriveRepository, "record_upload", autospec=True,
                          side_effect=record_failing_for_notes):
            result = _invoke(recording_renderer, ["upload", "all", "--date", DAY_ARG])

        assert result.exit_code == 0, result.stderr
        rendered = _rendered(recording_renderer)
        assert [(c[0], c[1]) for c in rendered] == [
            ("report", UPLOAD), ("report", UPLOAD), ("report", UPLOAD), ("report", UPLOAD_ALL),
        ]
        notes_result = rendered[0][2]
        assert notes_result.upload.artifact == "notes"
        assert len(notes_result.warnings) == 1
        assert "file id zqv-new-file" in notes_result.warnings[0]
        assert "zqv record insert failed" in notes_result.warnings[0]
        assert rendered[1][2].warnings == () and rendered[2][2].warnings == ()
        assert sorted(r.upload_type for r in _uploads(db_session)) == ["clockify", "report"]

    def test_a_missing_report_answered_y_uploads_clockify_and_exits_1(
        self, signed_in: _Drive, db_session: Session, recording_renderer: NonCallableMagicMock,
    ) -> None:
        _prepare("notes", signed_in, db_session)
        _prepare("clockify", signed_in, db_session)

        result = _invoke(recording_renderer, ["upload", "all", "--date", DAY_ARG], input="y\n")

        assert result.exit_code == 1
        rendered = _rendered(recording_renderer)
        assert [c[0] for c in rendered] == ["report", "warning", "report", "report"]
        assert "No report found for 2099-01-02" in rendered[1][1]
        assert rendered[1][2] is True
        assert rendered[2][2].upload.artifact == "clockify"
        summary = rendered[3][2]
        assert rendered[3][1] is UPLOAD_ALL
        assert [r.outcome for r in summary.uploads.rows] == ["uploaded", "failed", "uploaded"]
        assert "Error: 1 of 3 Drive uploads failed" in result.stderr
        assert sorted(r.upload_type for r in _uploads(db_session)) == ["clockify", "notes"]

    def test_a_missing_report_answered_n_leaves_clockify_not_reached_and_exits_1(
        self, signed_in: _Drive, db_session: Session, recording_renderer: NonCallableMagicMock,
    ) -> None:
        _prepare("notes", signed_in, db_session)
        _prepare("clockify", signed_in, db_session)

        result = _invoke(recording_renderer, ["upload", "all", "--date", DAY_ARG], input="n\n")

        assert result.exit_code == 1
        rendered = _rendered(recording_renderer)
        assert [c[0] for c in rendered] == ["report", "warning", "report"]
        summary = rendered[2][2]
        assert [r.outcome for r in summary.uploads.rows] == ["uploaded", "failed", "not reached"]
        assert summary.totals.not_reached == 1
        assert "Error: 1 of 3 Drive uploads failed" in result.stderr
        assert [r.upload_type for r in _uploads(db_session)] == ["notes"]

    def test_with_dry_run_renders_dry_runs_and_calls_no_client_method(
        self, signed_in: _Drive, db_session: Session, recording_renderer: NonCallableMagicMock,
    ) -> None:
        _prepare("notes", signed_in, db_session)

        result = _invoke(recording_renderer, ["upload", "all", "--date", DAY_ARG, "--dry-run"])

        assert result.exit_code == 0, result.stderr
        rendered = _rendered(recording_renderer)
        assert [(c[0], c[1], c[3]) for c in rendered] == [
            ("report", UPLOAD, True), ("report", UPLOAD, True), ("report", UPLOAD, True),
            ("report", UPLOAD_ALL, True),
        ]
        assert rendered[3][2].totals.dry_run == 3
        assert signed_in.client.method_calls == []
        assert _uploads(db_session) == []


class TestGDocsStatusCommand:

    def test_authenticated_shows_the_token_root_and_recent_uploads(
        self, signed_in: _Drive, db_session: Session, recording_renderer: NonCallableMagicMock,
    ) -> None:
        _record(db_session, "notes")

        result = _invoke(recording_renderer, ["status"])

        assert result.exit_code == 0, result.stderr
        view, status = recording_renderer.report.call_args.args
        assert view is STATUS
        assert (
            status.state.authenticated, status.state.token_path, status.state.root_name,
            status.state.reason, status.state.next_step,
        ) == (True, str(signed_in.token_path), ROOT, None, None)
        assert (DAY, "notes", FILENAMES["notes"]) in [
            (r.upload_date, r.upload_type, r.filename) for r in status.recent.rows
        ]
        assert signed_in.client_cls.mock_calls == []


class TestGDocsAuthCommandPaths:

    @staticmethod
    def _login_creds() -> Credentials:
        # A real login's credentials carry an expiry. Without one, token.json
        # loads back expired, and get_service() would refresh over the network.
        return Credentials(
            token="invented-new-access-token",
            refresh_token="invented-new-refresh-token",
            token_uri="https://oauth2.example.invalid/token",
            client_id="invented-client.apps.example.invalid",
            client_secret="invented-client-secret",
            scopes=gdrive_auth.SCOPES,
            expiry=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1),
        )

    def _assert_logged_in(
        self, result: object, drive: _Drive, renderer: NonCallableMagicMock, flow: MagicMock
    ) -> None:
        assert result.exit_code == 0, result.stderr
        flow.run_local_server.assert_called_once()
        period = date.today().strftime("%Y%m")
        drive.client.ensure_period_structure.assert_called_once_with(period)
        view, rendered = renderer.report.call_args.args
        assert view is AUTH
        assert (rendered.auth.outcome, rendered.auth.period) == ("logged in", period)
        assert [(r.name, r.folder_id) for r in rendered.folders.rows] == list(FOLDER_IDS.items())
        assert json.loads(drive.token_path.read_text())["token"] == "invented-new-access-token"

    def test_a_refresh_that_cannot_reach_google_exits_3_without_logging_in(
        self, drive: _Drive, recording_renderer: NonCallableMagicMock,
    ) -> None:
        _seed_token(drive.token_path, refresh_token="invented-refresh-token")

        with patch.object(Credentials, "refresh", autospec=True,
                          side_effect=TransportError("invented connection refused")), \
             patch("workmain.integrations.gdrive.auth.InstalledAppFlow",
                   autospec=True) as flow_cls:
            result = _invoke(recording_renderer, ["auth"])

        assert result.exit_code == 3
        assert result.stderr.count("Error:") == 1
        assert "invented connection refused" in result.stderr
        assert flow_cls.mock_calls == []
        recording_renderer.report.assert_not_called()

    def test_a_valid_token_without_reauth_is_already_authenticated_and_does_not_log_in(
        self, signed_in: _Drive, recording_renderer: NonCallableMagicMock,
    ) -> None:
        with patch("workmain.integrations.gdrive.auth.InstalledAppFlow",
                   autospec=True) as flow_cls:
            result = _invoke(recording_renderer, ["auth"])

        assert result.exit_code == 0, result.stderr
        view, rendered = recording_renderer.report.call_args.args
        assert view is AUTH
        assert (rendered.auth.outcome, rendered.folders.rows) == ("already authenticated", ())
        assert flow_cls.mock_calls == []
        assert signed_in.client_cls.mock_calls == []

    def test_reauth_with_a_valid_token_logs_in_then_verifies_the_folders(
        self, signed_in: _Drive, recording_renderer: NonCallableMagicMock,
    ) -> None:
        with patch("workmain.integrations.gdrive.auth.InstalledAppFlow",
                   autospec=True) as flow_cls:
            flow = _autospec_flow(flow_cls)
            flow.run_local_server.return_value = self._login_creds()
            result = _invoke(recording_renderer, ["auth", "--reauth"])

        self._assert_logged_in(result, signed_in, recording_renderer, flow)

    def test_a_revoked_refresh_token_without_reauth_reaches_login(
        self, drive: _Drive, recording_renderer: NonCallableMagicMock,
    ) -> None:
        _seed_token(drive.token_path, refresh_token="invented-revoked-refresh-token")
        revoked = RefreshError(
            "invalid_grant: Token has been expired or revoked.", {"error": "invalid_grant"},
            retryable=False,
        )

        with patch.object(Credentials, "refresh", autospec=True, side_effect=revoked), \
             patch("workmain.integrations.gdrive.auth.InstalledAppFlow",
                   autospec=True) as flow_cls:
            flow = _autospec_flow(flow_cls)
            flow.run_local_server.return_value = self._login_creds()
            result = _invoke(recording_renderer, ["auth"])

        self._assert_logged_in(result, drive, recording_renderer, flow)

    def test_an_unloadable_token_without_reauth_reaches_login(
        self, drive: _Drive, recording_renderer: NonCallableMagicMock,
    ) -> None:
        drive.token_path.parent.mkdir(parents=True, exist_ok=True)
        drive.token_path.write_text("{not json")

        with patch("workmain.integrations.gdrive.auth.InstalledAppFlow",
                   autospec=True) as flow_cls:
            flow = _autospec_flow(flow_cls)
            flow.run_local_server.return_value = self._login_creds()
            result = _invoke(recording_renderer, ["auth"])

        self._assert_logged_in(result, drive, recording_renderer, flow)

    def test_no_token_logs_in(
        self, drive: _Drive, recording_renderer: NonCallableMagicMock,
    ) -> None:
        with patch("workmain.integrations.gdrive.auth.InstalledAppFlow",
                   autospec=True) as flow_cls:
            flow = _autospec_flow(flow_cls)
            flow.run_local_server.return_value = self._login_creds()
            result = _invoke(recording_renderer, ["auth"])

        self._assert_logged_in(result, drive, recording_renderer, flow)
