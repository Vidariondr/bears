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
