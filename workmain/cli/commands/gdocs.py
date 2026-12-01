"""
CLI commands for archiving daily work artifacts to Google Drive.

Provides gdocs auth for authenticating or re-authenticating; gdocs status for
auth state, cached folders and recent uploads; gdocs upload notes for
converting DB notes to markdown and uploading via staging/notes/; gdocs
upload report for uploading staging/reports/daily_internal_YYYY-MM-DD.md;
gdocs upload clockify for uploading staging/clockify/Clockify_YYYYMMDD.pdf;
and gdocs upload all for running all three in sequence. Each command calls
workmain/services/gdrive_service.py, which decides everything it reports, and
hands the result to the renderer.

Drive structure:
    {GDRIVE_TIMECARDS_ROOT}/YYYYMM/Raw_Notes/
    {GDRIVE_TIMECARDS_ROOT}/YYYYMM/Reports/
    {GDRIVE_TIMECARDS_ROOT}/YYYYMM/Clockify/
"""

from collections.abc import Callable
from datetime import date

import click

from workmain.cli.output import (
    CollectionView,
    Column,
    Field,
    Renderer,
    ReportView,
    Section,
    WorkmAInGroup,
    pass_renderer,
)
from workmain.cli.params import DateParamType
from workmain.services import gdrive_service
from workmain.services.exceptions import IntegrationError, ServiceValidationError
from workmain.services.gdrive_service import DriveUploadAttempt
from workmain.services.unit_of_work import UnitOfWork

UPLOAD = ReportView(
    "Drive upload",
    "upload",
    (
        Field("artifact", "Artifact"),
        Field("filename", "File"),
        Field("destination", "Destination"),
        Field("outcome", "Outcome"),
        Field("staging_path", "Staged at"),
        Field("note_count", "Notes"),
        Field("file_found", "File found"),
        Field("drive_file_id", "Drive file id"),
        Field("hint", "Hint"),
    ),
    (),
    warnings_field="warnings",
    totals_when_empty=True,
)

UPLOAD_ALL = ReportView(
    "Drive uploads",
    "totals",
    (
        Field("uploaded", "Uploaded"),
        Field("already_uploaded", "Already uploaded"),
        Field("dry_run", "Dry run"),
        Field("failed", "Failed"),
        Field("not_reached", "Not reached"),
    ),
    (
        Section(
            "uploads",
            CollectionView(
                "uploads",
                (
                    Column("artifact", "Artifact", "key"),
                    Column("outcome", "Outcome", "key"),
                    Column("filename", "File", "key"),
                    Column("destination", "Destination", "text"),
                ),
            ),
        ),
    ),
    totals_when_empty=True,
)

_FOLDER_COLUMNS = (
    Column("period", "Period", "key"),
    Column("name", "Folder", "key"),
    Column("folder_id", "Folder id", "key"),
)

AUTH = ReportView(
    "Google Drive authentication",
    "auth",
    (
        Field("outcome", "Outcome"),
        Field("period", "Period"),
    ),
    (Section("folders", CollectionView("folders", _FOLDER_COLUMNS)),),
    totals_when_empty=True,
)

STATUS = ReportView(
    "Google Drive status",
    "state",
    (
        Field("authenticated", "Authenticated"),
        Field("reason", "Reason"),
        Field("token_path", "Token path"),
        Field("root_name", "Root folder"),
        Field("next_step", "Next step"),
    ),
    (
        Section("folders", CollectionView("cached folders", _FOLDER_COLUMNS)),
        Section(
            "recent",
            CollectionView(
                "recent uploads",
                (
                    Column("upload_date", "Date", "key"),
                    Column("upload_type", "Type", "key"),
                    Column("filename", "File", "key"),
                ),
            ),
        ),
    ),
    totals_when_empty=True,
)


# ---------------------------------------------------------------------------
# Command group
# ---------------------------------------------------------------------------

@click.group(cls=WorkmAInGroup)
def gdocs() -> None:
    """
    Google Drive integration commands.

    Archive daily work artifacts (notes, reports, Clockify PDFs) to a
    structured Google Drive folder hierarchy.

    \b
    Drive structure:
      {GDRIVE_TIMECARDS_ROOT}/YYYYMM/Raw_Notes/
      {GDRIVE_TIMECARDS_ROOT}/YYYYMM/Reports/
      {GDRIVE_TIMECARDS_ROOT}/YYYYMM/Clockify/
    """


# ---------------------------------------------------------------------------
# gdocs auth
# ---------------------------------------------------------------------------

@gdocs.command("auth")
@click.option("--reauth", is_flag=True, default=False,
              help="Force re-authentication even if a valid token exists.")
@pass_renderer
def gdocs_auth(renderer: Renderer, reauth: bool) -> None:
    """
    Authenticate with Google Drive.

    Prints a URL to open in a browser on this computer and sign in to Google.
    WorkmAIn opens no browser itself. It waits up to five minutes for Google's
    redirect to localhost, then saves the new token.
    Reuses the saved token, refreshing it if needed, unless --reauth is passed.
    After auth, verifies the current month's folder structure in Drive.

    \b
    Examples:
      workmain gdocs auth
      workmain gdocs auth --reauth
    """
    renderer.report(AUTH, gdrive_service.authenticate(reauth))


# ---------------------------------------------------------------------------
# gdocs status
# ---------------------------------------------------------------------------

@gdocs.command("status")
@pass_renderer
def gdocs_status(renderer: Renderer) -> None:
    """
    Show Google Drive integration status.

    Displays authentication state, cached folder IDs, and recent upload history.

    \b
    Example:
      workmain gdocs status
    """
    auth = gdrive_service.load_auth()
    renderer.report(STATUS, gdrive_service.get_status(UnitOfWork(), auth))


# ---------------------------------------------------------------------------
# gdocs upload <ARTIFACT>
# ---------------------------------------------------------------------------

@gdocs.group("upload", cls=WorkmAInGroup)
def gdocs_upload() -> None:
    """Upload work artifacts to Google Drive."""


def _upload_options(command: Callable[..., None]) -> Callable[..., None]:
    """Add the --date, --dry-run and --force options every upload command takes."""
    command = click.option("--force", is_flag=True, default=False,
                           help="Re-upload even if already uploaded for this date.")(command)
    command = click.option("--dry-run", is_flag=True, default=False,
                           help="Show what would be uploaded — no Drive writes.")(command)
    command = click.option("--date", "on_date", type=DateParamType(), default="today",
                           help="Target date YYYYMMDD. Default: today.")(command)
    return command


def _upload_one(renderer: Renderer, artifact: str, on_date: date, dry_run: bool,
                force: bool) -> None:
    """Open the archive, upload one artifact, and render the result."""
    archive = gdrive_service.open_archive()
    result = gdrive_service.upload(UnitOfWork(), archive, artifact, on_date, force, dry_run)
    renderer.report(UPLOAD, result, dry_run=dry_run)


@gdocs_upload.command("notes")
@_upload_options
@pass_renderer
def gdocs_upload_notes(renderer: Renderer, on_date: date, dry_run: bool, force: bool) -> None:
    """
    Export today's notes to markdown and upload to Drive.

    Queries the database for all notes on the target date, formats them
    as a markdown file, writes to staging/notes/, then uploads to
    {GDRIVE_TIMECARDS_ROOT}/YYYYMM/Raw_Notes/.

    \b
    Examples:
      workmain gdocs upload notes
      workmain gdocs upload notes --date 20260308
      workmain gdocs upload notes --dry-run
      workmain gdocs upload notes --force
    """
    _upload_one(renderer, "notes", on_date, dry_run, force)


@gdocs_upload.command("report")
@_upload_options
@pass_renderer
def gdocs_upload_report(renderer: Renderer, on_date: date, dry_run: bool, force: bool) -> None:
    """
    Upload the daily internal report from staging to Drive.

    Looks for staging/reports/daily_internal_YYYY-MM-DD.md and uploads
    to {GDRIVE_TIMECARDS_ROOT}/YYYYMM/Reports/.

    \b
    Examples:
      workmain gdocs upload report
      workmain gdocs upload report --date 20260308
      workmain gdocs upload report --dry-run
      workmain gdocs upload report --force
    """
    _upload_one(renderer, "report", on_date, dry_run, force)


@gdocs_upload.command("clockify")
@_upload_options
@pass_renderer
def gdocs_upload_clockify(renderer: Renderer, on_date: date, dry_run: bool, force: bool) -> None:
    """
    Upload the Clockify PDF from staging to Drive.

    Looks for staging/clockify/Clockify_YYYYMMDD.pdf and uploads
    to {GDRIVE_TIMECARDS_ROOT}/YYYYMM/Clockify/.

    \b
    Examples:
      workmain gdocs upload clockify
      workmain gdocs upload clockify --date 20260308
      workmain gdocs upload clockify --dry-run
      workmain gdocs upload clockify --force
    """
    _upload_one(renderer, "clockify", on_date, dry_run, force)


@gdocs_upload.command("all")
@_upload_options
@pass_renderer
def gdocs_upload_all(renderer: Renderer, on_date: date, dry_run: bool, force: bool) -> None:
    """
    Upload notes, report, and Clockify PDF to Drive in sequence.

    Runs upload notes, report, and clockify in order.
    After a failed upload, asks whether to continue with the remaining uploads.
    Exits non-zero when any upload failed.

    \b
    Examples:
      workmain gdocs upload all
      workmain gdocs upload all --date 20260308
      workmain gdocs upload all --dry-run
    """
    archive = gdrive_service.open_archive()
    attempts: list[DriveUploadAttempt] = []
    last = len(gdrive_service.ARTIFACTS) - 1
    for index, artifact in enumerate(gdrive_service.ARTIFACTS):
        try:
            result = gdrive_service.upload(
                UnitOfWork(), archive, artifact, on_date, force, dry_run
            )
        except (ServiceValidationError, IntegrationError) as error:
            attempts.append(DriveUploadAttempt(artifact=artifact, result=None, error=error))
            renderer.warning(str(error), stderr=True)
            if index < last and not click.confirm(
                "Continue with remaining uploads?", default=True
            ):
                break
            continue
        attempts.append(DriveUploadAttempt(artifact=artifact, result=result, error=None))
        renderer.report(UPLOAD, result, dry_run=dry_run)

    summary = gdrive_service.summarise(on_date, archive.root_name, attempts)
    renderer.report(UPLOAD_ALL, summary, dry_run=dry_run)
    if summary.error is not None:
        raise summary.error
