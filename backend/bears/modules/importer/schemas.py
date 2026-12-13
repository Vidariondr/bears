from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class TrackCandidate(BaseModel):
    source: str  # "acoustid+musicbrainz" | "itunes" | "deezer" | "musicbrainz" | "tags-only" | "filename"
    confidence: float

    title: str | None = None
    artist: str | None = None
    album: str | None = None
    album_artist: str | None = None
    track: int | None = None
    disc: int | None = None
    year: int | None = None
    musicbrainz_trackid: str | None = None
    musicbrainz_albumid: str | None = None
    cover_url: str | None = None

    fits_existing_album: bool = False
    existing_album_track_count: int | None = None


class PendingImportOut(BaseModel):
    id: str
    source_path: str
    status: str
    candidates: list[TrackCandidate]
    chosen_index: int | None
    error: str | None
    # "fingerprinting" | "acoustid_lookup" | "musicbrainz_lookup" | "itunes_search" |
    # "deezer_search" while matching runs; None otherwise.
    matching_step: str | None = None
    existing_tags: dict[str, Any] = {}  # core.tags.TrackTags field names (= Candidate field names)
    # Where Reject moved the file (inside the import folder's rejected area); None otherwise.
    rejected_path: str | None = None
    # When it was accepted/rejected; None while in flight or if not recorded.
    handled_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class AcceptRequest(BaseModel):
    candidate_index: int | None = None
    tags_override: dict[str, Any] | None = None
    force: bool = False


class SearchRequest(BaseModel):
    query: str = Field(min_length=1)
