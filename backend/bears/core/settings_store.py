"""Generic get/set over the `settings` table (bears.core.models.Setting). Lets things like the
library file-layout template be changed from the UI without a restart, instead of only being
fixed at boot via env vars."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.models import Setting

# key -> default value, for settings that are DB-overridable but need a sane out-of-the-box value.
DEFAULTS: dict[str, str] = {
    "library.layout_template": "{album_artist}/{album}/{track:02d} - {title}.{ext}",
}


async def get_setting(session: AsyncSession, key: str, default: str | None = None) -> str:
    result = await session.execute(select(Setting).where(Setting.key == key))
    setting = result.scalar_one_or_none()
    if setting is not None:
        return setting.value
    if default is not None:
        return default
    return DEFAULTS[key]


async def set_setting(session: AsyncSession, key: str, value: str) -> None:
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
