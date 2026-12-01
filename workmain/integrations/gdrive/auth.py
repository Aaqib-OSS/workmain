"""
OAuth2 credential management for the Google Drive integration.

Loading and logging in are separate. get_credentials() loads the saved token
and refreshes it when it has expired; it never starts a login, and raises
GDriveAuthError when one is needed. login(), called only by
`workmain gdocs auth`, runs the library's loopback flow: it prints a URL to open
in a browser on this computer, opens no browser itself, and waits up to
LOGIN_TIMEOUT_SECONDS for Google's redirect to a port on localhost. Both write
the token to a file created at mode 600.

Token file:       ~/.workmain/integrations/gdrive/token.json  (chmod 600)
Credentials file: ~/.workmain/integrations/gdrive/credentials.json  (chmod 600)
Scope:            https://www.googleapis.com/auth/drive.file
  (least-privilege — app can only see files it creates)
"""

import os
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from oauthlib.oauth2.rfc6749.errors import OAuth2Error

CREDENTIALS_PATH = Path.home() / ".workmain" / "integrations" / "gdrive" / "credentials.json"
TOKEN_PATH       = Path.home() / ".workmain" / "integrations" / "gdrive" / "token.json"
SCOPES           = ["https://www.googleapis.com/auth/drive.file"]
LOGIN_TIMEOUT_SECONDS = 300

_LOGIN_PROMPT = (
    "Open this URL in a browser on this computer and sign in to Google:\n\n"
    "{url}\n\n"
    "Waiting for Google's redirect to localhost..."
)


class GDriveAuthError(Exception):
    """Raised when Google Drive authentication fails or credentials are missing."""


def _require_client_secrets() -> None:
    """Raise GDriveAuthError if the OAuth client secrets file is missing."""
    if not CREDENTIALS_PATH.exists():
        raise GDriveAuthError(
            f"Google Drive credentials not found at {CREDENTIALS_PATH}.\n"
            "Download your OAuth client secret from Google Cloud Console\n"
            "and place it at that path (chmod 600)."
        )


def _write_token(creds: Credentials) -> None:
    """Write creds to TOKEN_PATH, a file at mode 600 before any content goes in."""
    TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(TOKEN_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.fchmod(fd, 0o600)
    except BaseException:
        os.close(fd)
        raise
    with os.fdopen(fd, "w") as token_file:
        token_file.write(creds.to_json())


def get_credentials() -> Credentials:
    """
    Load and return valid Google Drive credentials, without ever logging in.

    Behaviour:
    - A valid saved token is returned as it is.
    - An expired token with a refresh token is refreshed, saved and returned.
    - Any case that needs a login raises GDriveAuthError naming
      `workmain gdocs auth`, which runs login().

    Returns:
        Valid google.oauth2.credentials.Credentials instance.

    Raises:
        GDriveAuthError: If credentials.json is missing, there is no saved
            token, or the saved token is not valid and cannot be refreshed.
        google.auth.exceptions.RefreshError: If Google refuses the refresh.
        ValueError: If token.json lacks a key google-auth requires.
    """
    _require_client_secrets()

    if not TOKEN_PATH.exists():
        raise GDriveAuthError(
            f"No Google Drive token at {TOKEN_PATH}.\n"
            "Run: workmain gdocs auth"
        )

    creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)

    if creds.valid:
        return creds

    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        _write_token(creds)
        return creds

    raise GDriveAuthError(
        "The saved Google Drive token is not valid and cannot be refreshed.\n"
        "Run: workmain gdocs auth"
    )


def login() -> Credentials:
    """
    Sign in to Google through the loopback flow and save the new token.

    Prints a URL to open in a browser on this computer; no browser is opened
    here. Waits up to LOGIN_TIMEOUT_SECONDS for Google's redirect to a free
    port on localhost, then saves the token at mode 600. A failed login leaves
    any existing token as it was.

    Returns:
        The new google.oauth2.credentials.Credentials instance.

    Raises:
        GDriveAuthError: If credentials.json is missing, no sign-in arrives
            within LOGIN_TIMEOUT_SECONDS, or Google refuses the sign-in.
    """
    _require_client_secrets()

    flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_PATH), SCOPES)
    try:
        creds = flow.run_local_server(
            open_browser=False,
            port=0,
            timeout_seconds=LOGIN_TIMEOUT_SECONDS,
            authorization_prompt_message=_LOGIN_PROMPT,
        )
    except AttributeError as exc:
        # google-auth-oauthlib 1.2.0 signals a timeout only this way: no request
        # arrives, and it calls .replace() on the missing request URI.
        raise GDriveAuthError(
            f"No sign-in arrived within {LOGIN_TIMEOUT_SECONDS} seconds.\n"
            "Run: workmain gdocs auth"
        ) from exc
    except OAuth2Error as exc:
        raise GDriveAuthError(f"Google refused the sign-in: {exc}") from exc

    _write_token(creds)
    return creds


def get_service():
    """
    Build and return an authenticated Google Drive v3 service.

    Returns:
        Authenticated Drive v3 Resource object.

    Raises:
        GDriveAuthError: If credentials.json is missing.
    """
    creds = get_credentials()
    return build("drive", "v3", credentials=creds)


def is_authenticated() -> bool:
    """
    Return True if a valid (non-expired) token exists without attempting refresh.

    Used by `gdocs status` for a quick auth state check — does not trigger
    any OAuth flow.

    Returns:
        True if TOKEN_PATH exists and the token is currently valid.
    """
    if not TOKEN_PATH.exists():
        return False
    try:
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)
        return creds is not None and creds.valid
    except Exception:
        return False
