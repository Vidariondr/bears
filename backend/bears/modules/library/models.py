"""The Library module's own tables. Times are naive UTC."""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from bears.core.models import Base


class SpellingDismissal(Base):
    """A group of artist spellings the user said are Not the same artist (Spelled two ways):
    hidden until the Library credits another spelling with the same key."""

    __tablename__ = "library_spelling_dismissals"
    __table_args__ = (UniqueConstraint("key", "spellings"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String)  # `spellings.spelling_key` of each spelling
    spellings: Mapped[str] = mapped_column(Text)  # JSON array of the names, sorted
    created_at: Mapped[datetime] = mapped_column(DateTime)


class DismissedFolder(Base):
    """A Dismissed folder: a Leftover folder the user took off the list, with everything under
    it, so it's never offered for Delete. Forgotten once the folder is gone."""

    __tablename__ = "library_dismissed_folders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    path: Mapped[str] = mapped_column(String, unique=True)  # relative to the music folder
    created_at: Mapped[datetime] = mapped_column(DateTime)
