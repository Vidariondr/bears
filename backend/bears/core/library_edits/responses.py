"""What an edit's endpoints answer, shared by every router that runs Library edits (the
Library's and the audio editor's): a preview's plain-words verdict, and the response for an edit
the engine refused."""

from typing import Literal

from fastapi.responses import JSONResponse
from pydantic import BaseModel

from bears.core.library_edits.engine import ConfirmationNeeded, EditFailed, EditRefused


class EditPreviewOut(BaseModel):
    verdict: Literal["unchanged", "changes", "unknown"]
    messages: list[str]  # plain words: what the edit does to Navidrome's favorites and stars
    blocked: list[str]  # plain words: why saving would be refused
    confirm: str | None


def refused(exc: EditRefused | EditFailed) -> JSONResponse:
    """409 for an edit the engine refused (code `confirmation_needed` when it only wants the
    preview's `confirm`, else `edit_refused`), 500 for one whose write failed and was put back
    (code `edit_failed`). Both exceptions' messages are written for the user."""
    if isinstance(exc, ConfirmationNeeded):
        status, code = 409, "confirmation_needed"
    elif isinstance(exc, EditRefused):
        status, code = 409, "edit_refused"
    else:
        status, code = 500, "edit_failed"
    return JSONResponse({"detail": str(exc)}, status_code=status, headers={"X-Error-Code": code})
