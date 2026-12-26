"""One cover for every member of an Incoming album (`.scratch/album-review/spec.md`, "One cover
for every member"): the cover Accept album gives them all, by the Cover art mode.

The default is the first that exists: the album's Chosen cover (state `chosen_cover`, its image
in the Chosen cover store under `store_id`), a JPEG/PNG `cover.*` / `folder.*` / `front.*` in
the dropped folder itself, the chosen album Candidate's cover, the first member's Embedded
cover (the first, in path order, that has one). In file mode, a Folder cover already in the
library album folder is kept unless the user chose one (today's rules, `service._apply_cover`).

Accept album resolves the cover once (`image_for`, one download), then writes it to each file
(`service.apply_album_cover`), so a failure is one warning, never one per file."""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.covers import (
    COVER_TOO_LARGE,
    MAX_COVER_BYTES,
    CoverDownloadError,
    CoverImage,
    UnsupportedImageError,
    download_cover,
    find_folder_cover,
    find_front_cover,
    folder_cover_files,
)
from bears.core.settings_store import get_setting
from bears.modules.importer import album_state, chosen_cover, service
from bears.modules.importer.models import IncomingAlbum, PendingImport
from bears.modules.importer.schemas import AlbumCoverOut, AlbumCoverPick, ChosenCoverOut
from bears.modules.importer.service import ChooseCoverError
from bears.modules.importer.status import IncomingStatus

if TYPE_CHECKING:
    from bears.modules.importer.album_review import Review

STATE_KEY = "chosen_cover"
_STORE_PREFIX = "album-"
_NO_COVER = "Accepted without the album's cover"


def store_id(album_id: str) -> str:
    """The album's key in the Chosen cover store (Incoming tracks use their own id)."""
    return f"{_STORE_PREFIX}{album_id}"


def album_of_store_id(stored: str) -> str | None:
    """The album id a Chosen cover store key belongs to; None for an Incoming track's."""
    return stored.removeprefix(_STORE_PREFIX) if stored.startswith(_STORE_PREFIX) else None


async def file_mode(session: AsyncSession) -> bool:
    return await get_setting(session, "library.cover_art_mode") == "file"


def _url(album_id: str, kind: str) -> str:
    return f"/api/importer/albums/{album_id}/cover/{kind}"


def _jpeg_or_png(path: Path) -> CoverImage | None:
    try:
        return CoverImage.from_bytes(path.read_bytes())
    except (OSError, UnsupportedImageError):
        return None


def dropped_cover(album: IncomingAlbum) -> Path | None:
    """The cover image in the folder the album was dropped as (`cover.*`, `folder.*`, `front.*`,
    any case, JPEG or PNG by its bytes); None when grouped by hand or there's none."""
    if album.folder is None:
        return None
    return next(
        (p for p in folder_cover_files(Path(album.folder)) if _jpeg_or_png(p) is not None), None
    )


def _embedded_member(found: "Review") -> PendingImport | None:
    for member in found.members:
        if find_front_cover(Path(member.row.source_path)) is not None:
            return member.row
    return None


@dataclass(frozen=True)
class _Cover:
    source: str  # where it comes from: "dropped", "embedded", a source name, or "none"
    url: str | None  # where the panel loads it
    plan: dict[str, Any] | None  # what Accept album reads (`image_for`)
    chosen: bool = False


def _the_cover(found: "Review") -> _Cover:
    album = found.album
    picked = album.state.get(STATE_KEY)
    if picked and chosen_cover.exists(store_id(album.id)):
        url = f"{_url(album.id, 'chosen')}?v={picked.get('at', '')}"
        return _Cover(picked["source"], url, {"kind": "chosen"}, chosen=True)
    dropped = dropped_cover(album)
    if dropped is not None:
        return _Cover("dropped", _url(album.id, "dropped"), {"kind": "file", "path": str(dropped)})
    if found.chosen is not None and found.chosen.cover_url:
        url = found.chosen.cover_url
        return _Cover(found.chosen.source, url, {"kind": "url", "url": url})
    member = _embedded_member(found)
    if member is not None:
        url = f"/api/importer/pending/{member.id}/cover"
        return _Cover("embedded", url, {"kind": "embedded", "member_id": member.id})
    return _Cover("none", None, None)


def _outcome(found: "Review", file: bool, folder: Path | None) -> tuple[_Cover, list[str]]:
    """The cover Accept album leaves the album with and what it does with it."""
    cover = _the_cover(found)
    in_library = folder is not None and find_folder_cover(folder) is not None
    if file:
        if cover.chosen:
            return cover, ["will replace album cover" if in_library else "will be the folder cover"]
        if in_library:
            return _Cover("folder", _url(found.album.id, "folder"), None), ["kept"]
        return cover, ["will be the folder cover"] if cover.url else []
    shadowed = ["Navidrome will show the folder cover"] if in_library else []
    return cover, (["will embed"] if cover.url else []) + shadowed


def cover_out(found: "Review", file: bool, folder: Path | None) -> AlbumCoverOut:
    """The band's cover: `folder` is the library album folder Accept album puts the files in
    (None while it isn't known)."""
    cover, actions = _outcome(found, file, folder)
    picked = found.album.state.get(STATE_KEY) if cover.chosen else None
    dropped = dropped_cover(found.album)
    member = _embedded_member(found)
    return AlbumCoverOut(
        url=cover.url,
        source=cover.source,
        actions=actions,
        chosen=ChosenCoverOut(source=picked["source"], url=picked.get("url")) if picked else None,
        dropped_url=_url(found.album.id, "dropped") if dropped is not None else None,
        embedded_url=f"/api/importer/pending/{member.id}/cover" if member is not None else None,
        folder_url=_url(found.album.id, "folder")
        if folder is not None and find_folder_cover(folder) is not None
        else None,
    )


def accept_cover(found: "Review", file: bool, folder: Path | None) -> dict[str, Any]:
    """What Accept album's plan keeps of the cover (`accept.cover`): the `plan` to resolve
    (None: nothing to write, e.g. a library Folder cover kept) and whether the user chose it."""
    cover, _ = _outcome(found, file, folder)
    return {"plan": cover.plan, "chosen": cover.chosen}


async def image_for(
    session: AsyncSession, album_id: str, plan: dict[str, Any] | None
) -> tuple[CoverImage | None, str | None]:
    """The image a plan names, fetched once for every member, and a warning for the user when
    it can't be had."""
    if plan is None:
        return None, None
    kind = plan["kind"]
    if kind == "chosen":
        image = chosen_cover.load(store_id(album_id))
        return image, None if image else f"{_NO_COVER}: the cover you chose couldn't be found."
    if kind == "url":
        try:
            return await download_cover(plan["url"]), None
        except CoverDownloadError as exc:
            return None, f"{_NO_COVER}: {exc}."  # exc-text-ok: CoverDownloadError is copy
    if kind == "file":
        image = _jpeg_or_png(Path(plan["path"]))
        return image, None if image else f"{_NO_COVER}: couldn't read its cover file."
    row = await session.get(PendingImport, plan["member_id"])
    if row is None:
        return None, None
    path = row.library_path if row.status == IncomingStatus.ACCEPTED else row.source_path
    embedded = find_front_cover(Path(path)) if path else None
    try:
        return (CoverImage.from_bytes(embedded.data), None) if embedded else (None, None)
    except UnsupportedImageError:
        return None, f"{_NO_COVER}: the embedded cover isn't a JPEG or PNG."


# --- Change cover ------------------------------------------------------------------------------


async def _picked(found: "Review", pick: AlbumCoverPick, folder: Path | None) -> CoverImage:
    if pick.kind == "dropped":
        path = dropped_cover(found.album)
        if path is None:
            raise ChooseCoverError("The album's folder has no cover image.")
        return service._checked(path.read_bytes())
    if pick.kind == "embedded":
        member = _embedded_member(found)
        embedded = find_front_cover(Path(member.source_path)) if member else None
        if embedded is None:
            raise ChooseCoverError("None of these files has an embedded cover.")
        return service._checked(embedded.data)
    if pick.kind == "folder":
        path = find_folder_cover(folder) if folder is not None else None
        if path is None:
            raise ChooseCoverError("This album has no cover file.")
        return service._checked(path.read_bytes())
    if pick.kind == "candidate":
        candidate = next((c for c in found.candidates if c.id == pick.candidate_id), None)
        if candidate is None or not candidate.cover_url:
            raise ChooseCoverError("This Release has no cover.")
        return await service._downloaded(candidate.cover_url)
    if not pick.url or not pick.url.startswith(("http://", "https://")):
        raise ChooseCoverError("The cover link must start with http:// or https://.")
    return await service._downloaded(pick.url)


def _pick_source(found: "Review", pick: AlbumCoverPick) -> tuple[str, str | None]:
    if pick.kind == "candidate":
        candidate = next(c for c in found.candidates if c.id == pick.candidate_id)
        return candidate.source, candidate.cover_url
    if pick.kind == "url":
        return pick.source or "url", pick.url
    return pick.kind, None


def _keep(album: IncomingAlbum, image: CoverImage, source: str, url: str | None) -> None:
    chosen_cover.store(store_id(album.id), image)
    album.set_state(
        **{STATE_KEY: {"source": source, "url": url, "at": datetime.now(UTC).isoformat()}}
    )


async def choose(
    session: AsyncSession, found: "Review", pick: AlbumCoverPick, folder: Path | None
) -> None:
    """Make the pick the album's Chosen cover: fetched and checked now, so a bad pick fails
    here (ChooseCoverError, for the user) rather than at Accept album. Like every cover change
    here, refused (`AlbumActionRefused`) while Accept album runs."""
    album_state.refuse_while_accepting(found.album)
    image = await _picked(found, pick, folder)
    _keep(found.album, image, *_pick_source(found, pick))
    await album_state.commit(session)


async def choose_upload(session: AsyncSession, album: IncomingAlbum, data: bytes) -> None:
    album_state.refuse_while_accepting(album)
    if len(data) > MAX_COVER_BYTES:
        raise ChooseCoverError(service._sentence(COVER_TOO_LARGE))
    _keep(album, service._checked(data), "upload", None)
    await album_state.commit(session)


async def clear(session: AsyncSession, album: IncomingAlbum) -> None:
    """Use default."""
    album_state.refuse_while_accepting(album)
    forget(album)
    await album_state.commit(session)


def forget(album: IncomingAlbum) -> None:
    chosen_cover.remove(store_id(album.id))
    album.set_state(**{STATE_KEY: None})


def image_file(found: "Review", kind: str, folder: Path | None) -> CoverImage | Path | None:
    """The image a band URL serves: the stored Chosen cover, the dropped folder's image, or the
    library album folder's Folder cover."""
    if kind == "chosen":
        return chosen_cover.load(store_id(found.album.id))
    if kind == "dropped":
        return dropped_cover(found.album)
    return find_folder_cover(folder) if folder is not None else None
