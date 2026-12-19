"""The importer's cover search is `bears.core.cover_search` (shared with the Library); these names
stay importable from here."""

from bears.core.cover_search import (
    CoverArtArchiveCoverSearch,
    CoverSearchSource,
    DeezerCoverSearch,
    ItunesCoverSearch,
    cover_search,
    default_cover_search_sources,
    get_cover_search_sources,
    set_cover_search_sources,
)

__all__ = [
    "CoverArtArchiveCoverSearch",
    "CoverSearchSource",
    "DeezerCoverSearch",
    "ItunesCoverSearch",
    "cover_search",
    "default_cover_search_sources",
    "get_cover_search_sources",
    "set_cover_search_sources",
]
