from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ExistingAlbumTrack(BaseModel):
    """A track already in an Existing album folder (tags, falling back to the filename)."""

    disc: int | None = None
    track: int | None = None
    title: str
    filename: str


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
    # Both computed at serve time; None/False when the Candidate doesn't add to an Existing album.
    existing_album_tracks: list[ExistingAlbumTrack] | None = None
    track_number_taken: bool = False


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
    created_at: datetime
    updated_at: datetime


class AcceptRequest(BaseModel):
    candidate_index: int | None = None
    tags_override: dict[str, Any] | None = None
    force: bool = False


class SearchRequest(BaseModel):
    query: str = Field(min_length=1)
