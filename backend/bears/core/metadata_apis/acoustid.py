"""AcoustID: fingerprint a file with fpcalc and look the fingerprint up.

Every lookup carries two keys (https://acoustid.org/webservice): Bears' own application key,
shipped here as AcoustID intends, and the user's own user key (`settings.acoustid_user_key`,
from acoustid.org/api-key). Without a user key AcoustID is off. The latest lookup's verdict on
the keys is kept in memory (`status()`), so the importer and downloader can show the user when
AcoustID refuses one."""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import acoustid

from bears.config import settings
from bears.core import http

ACOUSTID_LOOKUP_URL = "https://api.acoustid.org/v2/lookup"

# Bears' application key, registered for Bears at acoustid.org/new-application. Public by design.
APP_KEY = "RW6FiSuHEm"

# AcoustID's error codes for a refused key: invalid user API key, user key required (from
# 2027-01-01, a lookup without one); invalid API key (the application key).
_USER_KEY_REFUSED_CODES = {6, 21}
_APP_KEY_REFUSED_CODE = 4

State = Literal["off", "on", "user_key_refused", "app_key_refused"]
Refusal = Literal["user_key_refused", "app_key_refused"]

# What the page shows, in plain words (no service or setting names), and how to fix it, naming
# AcoustID and the setting (the page's tooltip). None for both when AcoustID is on.
_NOT_MATCHED = "so tracks aren't matched by how they sound and downloads aren't checked"
_MESSAGES: dict[State, tuple[str | None, str | None]] = {
    "off": (
        f"Song recognition isn't set up, {_NOT_MATCHED}.",
        "AcoustID is off: set BEARS_ACOUSTID_USER_KEY to your own free AcoustID user key from"
        " acoustid.org/api-key.",
    ),
    "on": (None, None),
    "user_key_refused": (
        f"The song recognition service turned down your key, {_NOT_MATCHED}.",
        "AcoustID refused your user key: check BEARS_ACOUSTID_USER_KEY against your key at"
        " acoustid.org/api-key.",
    ),
    "app_key_refused": (
        f"The song recognition service turned Bears away, {_NOT_MATCHED}. This is a problem in"
        " Bears, not your setup: please report it.",
        "AcoustID refused Bears' own application key.",
    ),
}

# The latest lookup's refusal, or None: unknown at boot, or the latest lookup went through.
_refusal: Refusal | None = None


class LookupFailed(Exception):
    """AcoustID answered a lookup with an error (`code`): an ordinary failed lookup."""

    def __init__(self, code: int, message: str, text: str | None = None) -> None:
        super().__init__(text or f"AcoustID error {code} ({message})")
        self.code = code


class KeyRefused(LookupFailed):
    """AcoustID refused a lookup's user key or Bears' application key (`refusal`), with its
    error `code`."""

    def __init__(self, refusal: Refusal, code: int, message: str) -> None:
        which = "user key" if refusal == "user_key_refused" else "application key"
        super().__init__(code, message, f"AcoustID refused the {which}: error {code} ({message})")
        self.refusal = refusal


@dataclass(frozen=True)
class Status:
    """AcoustID's state as the importer's status and the downloader's connection answer it."""

    state: State
    # What the page shows, in plain words; None when AcoustID is on.
    message: str | None
    # How to fix it, naming AcoustID and its setting: the page's tooltip; None when on.
    detail: str | None


def enabled() -> bool:
    """Whether files are fingerprinted and looked up: only with a user key set."""
    return bool(settings.acoustid_user_key)


def status() -> Status:
    """Whether AcoustID is on, and the latest lookup's verdict on the keys."""
    state: State = "off" if not enabled() else _refusal or "on"
    return Status(state, *_MESSAGES[state])


def forget_key_state() -> None:
    """Back to the boot state: no lookup made yet (for tests)."""
    global _refusal
    _refusal = None


def _error(response) -> tuple[int, str] | None:
    """AcoustID's error reply (`{"status": "error", "error": {"code": N, "message": ...}}`) as
    (code, message), whatever its HTTP status; None for any other reply."""
    try:
        body = response.json()
    except ValueError:
        return None
    if not isinstance(body, dict) or body.get("status") != "error":
        return None
    error = body.get("error")
    if not isinstance(error, dict) or not isinstance(error.get("code"), int):
        return None
    return error["code"], str(error.get("message", ""))


async def lookup_fingerprint(fingerprint: str, duration: int) -> dict:
    """AcoustID's lookup reply. Raises `KeyRefused` when AcoustID refuses a key, an httpx error
    for an HTTP failure, or `LookupFailed` for any other error AcoustID answers with."""
    global _refusal
    params = {
        "fingerprint": fingerprint,
        "duration": str(duration),
        # AcoustID splits meta on spaces; httpx sends a space as "+" but a literal "+" as "%2B".
        "meta": "recordings releasegroups",
        "format": "json",
    }
    # Headers, not the URL's `client`/`user`: a key in a URL ends up in server and proxy logs.
    headers = {"Acoustid-App-Key": APP_KEY, "Acoustid-User-Key": settings.acoustid_user_key}
    async with http.client("acoustid") as client:
        response = await client.get(ACOUSTID_LOOKUP_URL, params=params, headers=headers)
    error = _error(response)
    if error is not None:
        code, message = error
        if code in _USER_KEY_REFUSED_CODES:
            _refusal = "user_key_refused"
            raise KeyRefused(_refusal, code, message)
        if code == _APP_KEY_REFUSED_CODE:
            _refusal = "app_key_refused"
            raise KeyRefused(_refusal, code, message)
    response.raise_for_status()
    if error is not None:
        # An error answered with 200 is still a failed lookup, not "no match".
        raise LookupFailed(*error)
    _refusal = None
    return response.json()


def fingerprint_file(path: Path) -> tuple[int, str]:
    """The file's duration (whole seconds) and chromaprint fingerprint, from fpcalc. Blocking:
    run it off the event loop."""
    duration, fingerprint = acoustid.fingerprint_file(str(path))
    if isinstance(fingerprint, bytes):
        fingerprint = fingerprint.decode("ascii")
    return int(duration), fingerprint
