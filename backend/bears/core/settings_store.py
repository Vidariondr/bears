"""Generic get/set over the `settings` table (bears.core.models.Setting). Lets things like the
library file-layout template be changed from the UI without a restart, instead of only being
fixed at boot via env vars."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core.library_layout import Layout, check_layout_template
from bears.core.models import Setting

# key -> default value, for settings that are DB-overridable but need a sane out-of-the-box value.
DEFAULTS: dict[str, str] = {
    "library.layout_template": "{album_artist}/{album}/{track:02d} - {title}.{ext}",
    # "on" = the layout replaces : * ? " < > | with _ in folder and file names, as Picard's
    # Windows-compatible file names do; "off" = those characters stay.
    "library.windows_compatible_names": "on",
    # Cover art mode (GLOSSARY.md): "embedded" (a cover inside each file) or "file" (a Folder
    # cover per album, Embedded covers cleared).
    "library.cover_art_mode": "embedded",
    # ReplayGain (GLOSSARY.md): "on" = Accept measures the track and writes its track gain/peak;
    # "off" = Accept leaves any ReplayGain tags in the file as they are.
    "library.replaygain": "on",
    # Whose ListenBrainz playlists Discovery shows; "" = none (its home asks for one).
    "discovery.listenbrainz_username": "",
}

# key -> the only values it may take; keys not listed take any string.
CHOICES: dict[str, tuple[str, ...]] = {
    "library.cover_art_mode": ("embedded", "file"),
    "library.replaygain": ("on", "off"),
    "library.windows_compatible_names": ("on", "off"),
}


class InvalidSettingError(ValueError):
    pass


async def get_setting(session: AsyncSession, key: str, default: str | None = None) -> str:
    result = await session.execute(select(Setting).where(Setting.key == key))
    setting = result.scalar_one_or_none()
    if setting is not None:
        return setting.value
    if default is not None:
        return default
    return DEFAULTS[key]


async def library_layout(session: AsyncSession) -> Layout:
    """The layout every library path is rendered with (Accept, the Library's edits)."""
    return Layout(
        template=await get_setting(session, "library.layout_template"),
        windows_compatible=await get_setting(session, "library.windows_compatible_names") == "on",
    )


async def set_setting(session: AsyncSession, key: str, value: str) -> None:
    """Store `value` for `key`. Raises `InvalidSettingError` for a value outside the key's
    `CHOICES`, and `UnusableLayoutError` (its `kind` says what's wrong) for a layout template
    that can't place a track; either way nothing is stored."""
    allowed = CHOICES.get(key)
    if allowed is not None and value not in allowed:
        raise InvalidSettingError(f"{key} must be one of: {', '.join(allowed)}")
    if key == "library.layout_template":
        check_layout_template(settings.library_dir, value)
    result = await session.execute(select(Setting).where(Setting.key == key))
    setting = result.scalar_one_or_none()
    if setting is None:
        session.add(Setting(key=key, value=value))
    else:
        setting.value = value
    await session.commit()


async def get_all_settings(session: AsyncSession) -> dict[str, str]:
    result = await session.execute(select(Setting))
    overrides = {row.key: row.value for row in result.scalars()}
    return {**DEFAULTS, **overrides}
