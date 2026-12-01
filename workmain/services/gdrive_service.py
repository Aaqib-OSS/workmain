"""
What is uploaded to Google Drive for a day, its duplicate check, the uploads and their records.

A day's archive is three artifacts: the day's notes as markdown, the daily
internal report and the Clockify PDF, each uploaded to
{GDRIVE_TIMECARDS_ROOT}/YYYYMM/<subfolder>/. A use case that calls Drive
receives a DriveArchive from its caller (open_archive()), reads what it needs
inside its unit of work, turns it into plain values there, and leaves the
unit of work before it writes the staging file and calls the archive, so the
unit of work holds nothing open during the call. The archive records each
upload in a UnitOfWork(record=True) of its own
(docs/standards/4-database.md §4.1, §4.3). authenticate() and load_auth()
make the calls to Google that sign in or refresh the token; get_status()
receives load_auth()'s result and makes no outside call.

No function here prints or asks. Requires GDRIVE_TIMECARDS_ROOT, the name of
the Drive folder that holds the archive, and the token and client secrets
workmain.integrations.gdrive.auth reads.
"""

import os
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from workmain.integrations.gdrive import auth as gdrive_auth
from workmain.integrations.gdrive import cache as folder_cache
from workmain.integrations.gdrive.client import GDriveClient, GDriveClientError
from workmain.services import clockify_service
from workmain.services.exceptions import IntegrationError, ServiceValidationError
from workmain.services.results import Page
from workmain.services.unit_of_work import UnitOfWork

# Project root: workmain/services/gdrive_service.py -> 3 parents up
_PROJECT_ROOT = Path(__file__).parent.parent.parent
NOTES_DIR = _PROJECT_ROOT / "staging" / "notes"
REPORTS_DIR = _PROJECT_ROOT / "staging" / "reports"

ARTIFACTS = ("notes", "report", "clockify")

_SUBFOLDERS = {"notes": "Raw_Notes", "report": "Reports", "clockify": "Clockify"}
_MIME_TYPES = {"notes": "text/markdown", "report": "text/markdown", "clockify": "application/pdf"}
_MISSING_FILE = {
    "report": ("No report found for {on_date}.", "Run: workmain reports save daily_internal"),
    "clockify": ("No Clockify PDF found for {on_date}.", "Run: workmain clockify report save daily"),
}
_ALREADY_UPLOADED_HINT = "Already uploaded for this date; --force uploads another copy."
_LOGIN_STEP = "Run: workmain gdocs auth"
_ROOT_NOT_SET = "GDRIVE_TIMECARDS_ROOT is not set. Add it to your .env file."


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ArchivedFile:
    """
    A file the archive put in Drive.

    Attributes:
        drive_file_id: The Drive file id the upload returned.
        folder: Where it went, as <root_name>/<YYYYMM>/<subfolder>/.
        warning: The §4.3 line when recording the upload failed, else None.
    """

    drive_file_id: str
    folder: str
    warning: str | None


@dataclass(frozen=True)
class DriveUpload:
    """
    What one upload did, or under a dry run would do.

    Attributes:
        artifact: 'notes', 'report' or 'clockify'.
        filename: The file's name, locally and in Drive.
        destination: <root_name>/<YYYYMM>/<subfolder>/.
        outcome: 'uploaded', 'already uploaded' or 'dry run'.
        staging_path: The local file uploaded, or that would be.
        note_count: The day's notes, under a notes dry run only.
        file_found: Whether the staging file exists, under a report or
            Clockify dry run only.
        drive_file_id: The Drive file id, when uploaded.
        hint: What to do next, where there is something.
    """

    artifact: str
    filename: str
    destination: str
    outcome: str
    staging_path: str
    note_count: int | None
    file_found: bool | None
    drive_file_id: str | None
    hint: str | None


@dataclass(frozen=True)
class DriveUploadResult:
    """
    The result of one upload.

    Attributes:
        filters: (("date", on_date),).
        upload: What the upload did.
        warnings: The record failure, when the upload was not recorded.
    """

    filters: tuple[tuple[str, object], ...]
    upload: DriveUpload
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class DriveUploadAttempt:
    """
    One upload `upload all` attempted: its result, or the error it raised.

    Attributes:
        artifact: 'notes', 'report' or 'clockify'.
        result: The upload's result, or None when it raised.
        error: The ServiceValidationError or IntegrationError it raised, or None.
    """

    artifact: str
    result: DriveUploadResult | None
    error: Exception | None


@dataclass(frozen=True)
class DriveUploadRow:
    """
    One artifact's line in the `upload all` summary.

    Attributes:
        artifact: 'notes', 'report' or 'clockify'.
        outcome: 'uploaded', 'already uploaded', 'dry run', 'failed' or 'not reached'.
        filename: The file's name.
        destination: <root_name>/<YYYYMM>/<subfolder>/.
    """

    artifact: str
    outcome: str
    filename: str
    destination: str


@dataclass(frozen=True)
class DriveUploadTotals:
    """
    How many artifacts ended in each outcome.

    Attributes:
        uploaded: Uploaded.
        already_uploaded: Skipped as already uploaded.
        dry_run: Shown under a dry run.
        failed: Raised an error.
        not_reached: Never attempted, after a stop.
    """

    uploaded: int
    already_uploaded: int
    dry_run: int
    failed: int
    not_reached: int


@dataclass(frozen=True)
class DriveUploadsResult:
    """
    The `upload all` summary.

    Attributes:
        filters: (("date", on_date),).
        totals: The count of each outcome.
        uploads: One row per artifact, in ARTIFACTS order.
        error: The error to raise once the summary is shown, or None when
            nothing failed.
    """

    filters: tuple[tuple[str, object], ...]
    totals: DriveUploadTotals
    uploads: Page[DriveUploadRow]
    error: Exception | None


@dataclass(frozen=True)
class DriveAuthOutcome:
    """
    What `gdocs auth` did.

    Attributes:
        outcome: 'already authenticated' or 'logged in'.
        period: The month whose folders were verified after a login, or None.
    """

    outcome: str
    period: str | None


@dataclass(frozen=True)
class DriveFolderRow:
    """
    One Drive folder id.

    Attributes:
        period: The month, YYYYMM.
        name: 'root' for the month's folder, or its subfolder's name.
        folder_id: The Drive folder id.
    """

    period: str
    name: str
    folder_id: str


@dataclass(frozen=True)
class DriveAuthResult:
    """
    The result of `gdocs auth`.

    Attributes:
        filters: Empty.
        auth: What it did.
        folders: The current month's folders verified after a login.
    """

    filters: tuple[tuple[str, object], ...]
    auth: DriveAuthOutcome
    folders: Page[DriveFolderRow]


@dataclass(frozen=True)
class DriveAuthState:
    """
    Whether the saved token is usable, as load_auth() found it.

    Attributes:
        authenticated: True when get_credentials() returned credentials.
        reason: The auth error's message when not authenticated, else None.
        next_step: `Run: workmain gdocs auth` when a login fixes the
            failure, else None.
        root_name: GDRIVE_TIMECARDS_ROOT, or None when unset.
        token_path: Where the token is kept.
    """

    authenticated: bool
    reason: str | None
    next_step: str | None
    root_name: str | None
    token_path: str


@dataclass(frozen=True)
class DriveStatusState:
    """
    The auth part of `gdocs status`.

    Attributes:
        authenticated: Whether the saved token is usable.
        reason: Why not, when not authenticated, else None.
        token_path: Where the token is kept, when authenticated, else None.
        root_name: GDRIVE_TIMECARDS_ROOT, when authenticated, else None.
        next_step: `Run: workmain gdocs auth` when not authenticated and a
            login fixes it, else None.
    """

    authenticated: bool
    reason: str | None
    token_path: str | None
    root_name: str | None
    next_step: str | None


@dataclass(frozen=True)
class DriveRecentUpload:
    """
    One recorded upload.

    Attributes:
        upload_date: The day the file is for.
        upload_type: 'notes', 'report' or 'clockify'.
        filename: The file's name.
    """

    upload_date: date
    upload_type: str
    filename: str


@dataclass(frozen=True)
class DriveStatus:
    """
    The result of `gdocs status`.

    Attributes:
        filters: Empty.
        state: The auth state.
        folders: The cached folder ids, sorted by period, when authenticated.
        recent: The five most recent recorded uploads, when authenticated.
    """

    filters: tuple[tuple[str, object], ...]
    state: DriveStatusState
    folders: Page[DriveFolderRow]
    recent: Page[DriveRecentUpload]


# ---------------------------------------------------------------------------
# The archive: the outside-call dependency
# ---------------------------------------------------------------------------


def _destination(root_name: str, artifact: str, on_date: date) -> str:
    """Return <root_name>/<YYYYMM>/<subfolder>/ for the artifact and day."""
    return f"{root_name}/{on_date.strftime('%Y%m')}/{_SUBFOLDERS[artifact]}/"


class DriveArchive:
    """
    Uploads a day's artifact to Drive and records the upload.

    Attributes:
        root_name: GDRIVE_TIMECARDS_ROOT, the folder that holds the archive.
    """

    def __init__(self, client: GDriveClient, root_name: str) -> None:
        """
        Build the archive over an authenticated client.

        Args:
            client: The Drive client the uploads go through.
            root_name: GDRIVE_TIMECARDS_ROOT.
        """
        self._client = client
        self.root_name = root_name

    def upload(self, artifact: str, on_date: date, local_path: Path) -> ArchivedFile:
        """
        Upload the file into the day's month folder, then record the upload.

        The record is written in a UnitOfWork(record=True) of its own
        (docs/standards/4-database.md §4.3). A record that fails does not
        raise: the file is in Drive, so the failure is returned as the
        warning.

        Args:
            artifact: 'notes', 'report' or 'clockify'.
            on_date: The day the file is for.
            local_path: The staging file to upload; its name is the Drive name.

        Returns:
            The Drive file id, the folder, and the record failure, if any.

        Raises:
            IntegrationError: Drive refused or failed the folder check or the upload.
        """
        filename = local_path.name
        try:
            folder_ids = self._client.ensure_period_structure(on_date.strftime("%Y%m"))
            folder_id = folder_ids[_SUBFOLDERS[artifact]]
            drive_file_id = self._client.upload_file(
                local_path=local_path,
                folder_id=folder_id,
                filename=filename,
                mime_type=_MIME_TYPES[artifact],
            )
        except GDriveClientError as exc:
            raise IntegrationError(f"Drive API error: {exc}") from exc

        warning = None
        try:
            with UnitOfWork(record=True) as uow:
                uow.gdrive_uploads.record_upload(
                    local_path=str(local_path),
                    drive_file_id=drive_file_id,
                    drive_folder_id=folder_id,
                    filename=filename,
                    upload_type=artifact,
                    upload_date=on_date,
                )
        except Exception as exc:
            warning = (
                f"Uploaded {filename} to Drive (file id {drive_file_id}), but recording "
                f"the upload failed: {exc}. A later upload of this file will not be "
                "recognised as a duplicate."
            )
        return ArchivedFile(
            drive_file_id=drive_file_id,
            folder=_destination(self.root_name, artifact, on_date),
            warning=warning,
        )


def _require_root() -> str:
    """Return GDRIVE_TIMECARDS_ROOT, or raise ServiceValidationError when unset or blank."""
    root_name = os.environ.get("GDRIVE_TIMECARDS_ROOT", "").strip()
    if not root_name:
        raise ServiceValidationError(_ROOT_NOT_SET)
    return root_name


def open_archive() -> DriveArchive:
    """
    Build the Drive archive the upload use cases receive. Reads no database.

    Returns:
        A DriveArchive over an authenticated client.

    Raises:
        ServiceValidationError: GDRIVE_TIMECARDS_ROOT is not set, or
            credentials.json is missing.
        IntegrationError: Any other Drive auth failure, an unreachable
            refresh included.
    """
    root_name = _require_root()
    try:
        service = gdrive_auth.get_service()
    except gdrive_auth.GDriveNotConfiguredError as exc:
        raise ServiceValidationError(str(exc)) from exc
    except gdrive_auth.GDriveAuthError as exc:
        raise IntegrationError(str(exc)) from exc
    return DriveArchive(GDriveClient(service), root_name)


# ---------------------------------------------------------------------------
# Uploads
# ---------------------------------------------------------------------------


def _filename(artifact: str, on_date: date) -> str:
    """Return the artifact's file name for the day."""
    if artifact == "notes":
        return f"Daily_Notes_{on_date.strftime('%Y%m%d')}.md"
    if artifact == "report":
        return f"daily_internal_{on_date.strftime('%Y-%m-%d')}.md"
    return f"Clockify_{on_date.strftime('%Y%m%d')}.pdf"


def _staging_path(artifact: str, on_date: date) -> Path:
    """Return the staging file the artifact is uploaded from."""
    folder = {
        "notes": NOTES_DIR,
        "report": REPORTS_DIR,
        "clockify": clockify_service.CLOCKIFY_DIR,
    }[artifact]
    return folder / _filename(artifact, on_date)


def _notes_markdown(notes: list, on_date: date) -> str:
    """
    Format the day's notes as the archive's markdown.

    One `## [tag] [tag] HH:MM` heading per note, in the order given, with the
    note's content under it; a note without tags shows [internal-only]. A
    generated-at footer closes it.
    """
    lines = [f"# Daily Notes — {on_date.strftime('%Y-%m-%d')}", ""]
    for note in notes:
        tags = note.tags or []
        tag_str = " ".join(f"[{t}]" for t in tags) if tags else "[internal-only]"
        time_str = note.created_at.strftime("%H:%M") if note.created_at else "00:00"
        lines.append(f"## {tag_str} {time_str}")
        lines.append(note.content if note.content else "")
        lines.append("")
    lines.append("---")
    lines.append(f"*Generated by WorkmAIn on {datetime.now().strftime('%Y-%m-%d %H:%M')}*")
    return "\n".join(lines)


def upload(
    uow: UnitOfWork,
    archive: DriveArchive,
    artifact: str,
    on_date: date,
    force: bool,
    dry_run: bool,
) -> DriveUploadResult:
    """
    Upload one artifact for a day, unless it is already uploaded.

    Notes: unless force, an upload already recorded returns 'already
    uploaded'; then the day's notes are read and, under dry_run, counted.
    Otherwise their markdown is written to NOTES_DIR and uploaded. Report and
    Clockify: under dry_run, whether the staging file exists; a missing file
    raises; unless force, an upload already recorded returns 'already
    uploaded'; otherwise the file is uploaded. The unit of work is left
    before the staging file is written and the archive is called.

    Args:
        uow: A unit of work not yet entered.
        archive: The archive that uploads and records.
        artifact: 'notes', 'report' or 'clockify'.
        on_date: The day.
        force: Upload even when an upload is already recorded.
        dry_run: Report what would be uploaded, and change nothing.

    Returns:
        What the upload did, and the record failure among its warnings.

    Raises:
        ServiceValidationError: The report or Clockify staging file is missing.
        IntegrationError: Drive failed the upload.
    """
    filename = _filename(artifact, on_date)
    local_path = _staging_path(artifact, on_date)
    filters = (("date", on_date),)

    def result(
        outcome: str,
        note_count: int | None = None,
        file_found: bool | None = None,
        drive_file_id: str | None = None,
        hint: str | None = None,
    ) -> DriveUploadResult:
        return DriveUploadResult(
            filters=filters,
            upload=DriveUpload(
                artifact=artifact,
                filename=filename,
                destination=_destination(archive.root_name, artifact, on_date),
                outcome=outcome,
                staging_path=str(local_path),
                note_count=note_count,
                file_found=file_found,
                drive_file_id=drive_file_id,
                hint=hint,
            ),
            warnings=(),
        )

    if artifact == "notes":
        with uow:
            duplicate = not force and uow.gdrive_uploads.already_uploaded(
                filename, on_date, artifact
            )
            if not duplicate:
                notes = uow.notes.get_by_date(on_date)
                note_count = len(notes)
                content = None if dry_run else _notes_markdown(notes, on_date)
        if duplicate:
            return result("already uploaded", hint=_ALREADY_UPLOADED_HINT)
        if dry_run:
            return result("dry run", note_count=note_count)
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_text(content, encoding="utf-8")
    else:
        message, hint = _MISSING_FILE[artifact]
        found = local_path.exists()
        if dry_run:
            return result("dry run", file_found=found, hint=None if found else hint)
        if not found:
            raise ServiceValidationError(f"{message.format(on_date=on_date)} {hint}")
        with uow:
            duplicate = not force and uow.gdrive_uploads.already_uploaded(
                filename, on_date, artifact
            )
        if duplicate:
            return result("already uploaded", hint=_ALREADY_UPLOADED_HINT)

    archived = archive.upload(artifact, on_date, local_path)
    uploaded = result("uploaded", drive_file_id=archived.drive_file_id)
    if archived.warning is None:
        return uploaded
    return DriveUploadResult(
        filters=uploaded.filters, upload=uploaded.upload, warnings=(archived.warning,)
    )


def summarise(
    on_date: date, root_name: str, attempts: list[DriveUploadAttempt]
) -> DriveUploadsResult:
    """
    Build the `upload all` summary from the attempts made, in ARTIFACTS order.

    Args:
        on_date: The day.
        root_name: GDRIVE_TIMECARDS_ROOT, for each row's destination.
        attempts: The attempts made, at most one per artifact.

    Returns:
        One row per artifact, the totals, and the error to raise when any
        attempt failed: an IntegrationError when any failure was one, else a
        ServiceValidationError, each saying how many of the uploads failed.
    """
    by_artifact = {attempt.artifact: attempt for attempt in attempts}
    rows = []
    failures = []
    for artifact in ARTIFACTS:
        attempt = by_artifact.get(artifact)
        if attempt is None:
            outcome = "not reached"
        elif attempt.error is not None:
            outcome = "failed"
            failures.append(attempt.error)
        else:
            outcome = attempt.result.upload.outcome
        rows.append(DriveUploadRow(
            artifact=artifact,
            outcome=outcome,
            filename=_filename(artifact, on_date),
            destination=_destination(root_name, artifact, on_date),
        ))

    def count(outcome: str) -> int:
        return sum(1 for row in rows if row.outcome == outcome)

    error = None
    if failures:
        message = f"{len(failures)} of {len(ARTIFACTS)} Drive uploads failed"
        if any(isinstance(failure, IntegrationError) for failure in failures):
            error = IntegrationError(message)
        else:
            error = ServiceValidationError(message)

    return DriveUploadsResult(
        filters=(("date", on_date),),
        totals=DriveUploadTotals(
            uploaded=count("uploaded"),
            already_uploaded=count("already uploaded"),
            dry_run=count("dry run"),
            failed=count("failed"),
            not_reached=count("not reached"),
        ),
        uploads=Page(rows=tuple(rows), total=len(rows)),
        error=error,
    )


# ---------------------------------------------------------------------------
# Auth and status
# ---------------------------------------------------------------------------


def authenticate(reauth: bool) -> DriveAuthResult:
    """
    Sign in to Google Drive when needed, and verify the month's folders after a sign-in.

    Without reauth, a usable saved token returns 'already authenticated' and
    touches Drive no further. A failure a login fixes leads to login(); a
    missing credentials.json or an unreachable refresh raises without one.

    Args:
        reauth: Sign in even when the saved token is usable.

    Returns:
        The outcome, and after a login the current month's folder ids.

    Raises:
        ServiceValidationError: GDRIVE_TIMECARDS_ROOT is not set, or
            credentials.json is missing.
        IntegrationError: The refresh could not reach Google, the login
            failed, or Drive failed the folder check.
    """
    _require_root()
    if not reauth:
        try:
            gdrive_auth.get_credentials()
        except gdrive_auth.GDriveNotConfiguredError as exc:
            raise ServiceValidationError(str(exc)) from exc
        except gdrive_auth.GDriveUnreachableError as exc:
            raise IntegrationError(str(exc)) from exc
        except gdrive_auth.GDriveAuthError:
            pass
        else:
            return DriveAuthResult(
                filters=(),
                auth=DriveAuthOutcome(outcome="already authenticated", period=None),
                folders=Page(rows=(), total=0),
            )

    try:
        gdrive_auth.login()
        service = gdrive_auth.get_service()
    except gdrive_auth.GDriveNotConfiguredError as exc:
        raise ServiceValidationError(str(exc)) from exc
    except gdrive_auth.GDriveAuthError as exc:
        raise IntegrationError(str(exc)) from exc

    period = date.today().strftime("%Y%m")
    try:
        folder_ids = GDriveClient(service).ensure_period_structure(period)
    except GDriveClientError as exc:
        raise IntegrationError(f"Drive API error: {exc}") from exc
    rows = tuple(
        DriveFolderRow(period=period, name=name, folder_id=folder_id)
        for name, folder_id in folder_ids.items()
    )
    return DriveAuthResult(
        filters=(),
        auth=DriveAuthOutcome(outcome="logged in", period=period),
        folders=Page(rows=rows, total=len(rows)),
    )


def load_auth() -> DriveAuthState:
    """
    Find whether the saved token is usable, refreshing it when it has expired.

    This is the outside call `gdocs status` makes before get_status(): the
    refresh may reach Google and rewrite token.json. A Drive auth failure is
    reported, not raised.

    Returns:
        Whether it is usable, and when not, the reason and, where a login
        fixes it, the next step.
    """
    root_name = os.environ.get("GDRIVE_TIMECARDS_ROOT", "").strip() or None
    token_path = str(gdrive_auth.TOKEN_PATH)
    try:
        gdrive_auth.get_credentials()
    except gdrive_auth.GDriveAuthError as exc:
        login_fixes = not isinstance(
            exc, (gdrive_auth.GDriveNotConfiguredError, gdrive_auth.GDriveUnreachableError)
        )
        return DriveAuthState(
            authenticated=False,
            reason=str(exc),
            next_step=_LOGIN_STEP if login_fixes else None,
            root_name=root_name,
            token_path=token_path,
        )
    return DriveAuthState(
        authenticated=True,
        reason=None,
        next_step=None,
        root_name=root_name,
        token_path=token_path,
    )


def get_status(uow: UnitOfWork, auth: DriveAuthState) -> DriveStatus:
    """
    Report the auth state and, when authenticated, the cached folders and recent uploads.

    Args:
        uow: A unit of work not yet entered.
        auth: load_auth()'s result.

    Returns:
        The state, with the token path and root folder when authenticated
        and the reason and next step when not, and the folders and recent
        uploads, empty when not authenticated.
    """
    if not auth.authenticated:
        return DriveStatus(
            filters=(),
            state=DriveStatusState(
                authenticated=False,
                reason=auth.reason,
                token_path=None,
                root_name=None,
                next_step=auth.next_step,
            ),
            folders=Page(rows=(), total=0),
            recent=Page(rows=(), total=0),
        )

    folders = tuple(
        DriveFolderRow(period=period, name=name, folder_id=folder_id)
        for period, entries in sorted(folder_cache.load_cache().items())
        for name, folder_id in entries.items()
    )
    with uow:
        recent = tuple(
            DriveRecentUpload(
                upload_date=row.upload_date, upload_type=row.upload_type, filename=row.filename
            )
            for row in uow.gdrive_uploads.get_recent_uploads(limit=5)
        )
    return DriveStatus(
        filters=(),
        state=DriveStatusState(
            authenticated=True,
            reason=None,
            token_path=auth.token_path,
            root_name=auth.root_name,
            next_step=None,
        ),
        folders=Page(rows=folders, total=len(folders)),
        recent=Page(rows=recent, total=len(recent)),
    )
