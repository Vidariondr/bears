from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App configuration. All fields are overridable via BEARS_* env vars or a .env file."""

    model_config = SettingsConfigDict(env_prefix="BEARS_", env_file=".env", extra="ignore")

    # The two Docker mounts.
    import_dir: Path = Path("/data/import")
    library_dir: Path = Path("/data/library")

    # Deliberately outside the import/library mounts: this is Bears' own internal state,
    # not part of the music library the user curates.
    db_path: Path = Path("/app/state/bears.db")

    @property
    def state_dir(self) -> Path:
        """Bears' data folder: the database's folder, which also holds anything else Bears keeps
        for itself (e.g. the importer's Chosen covers)."""
        return self.db_path.parent

    navidrome_url: str = "http://navidrome:4533"
    navidrome_username: str = ""
    navidrome_password: str = ""

    acoustid_api_key: str = ""
    app_contact: str = ""  # used in the MusicBrainz User-Agent header per their API etiquette

    # Navidrome's PID.Track / PID.Album expressions, mirrored here so core/pid.py can tell
    # whether an edit is about to change a track's/album's persistent ID. Defaults match
    # Navidrome's own current defaults; override if the user has customized their Navidrome config.
    pid_track_expr: str = "musicbrainz_trackid|albumid,discnumber,tracknumber,title"
    pid_album_expr: str = "musicbrainz_albumid|albumartistid,album,albumversion"
    # Navidrome's split rules for a single artist/album artist string (its `Tags.Artists.Split`),
    # mirrored the same way so the review page can show which artists Navidrome will make of a
    # Candidate without Separate artists. Matched ignoring case. Set as JSON, e.g.
    # BEARS_NAVIDROME_ARTIST_SPLIT='[" / ", "; "]', if you've customized Navidrome's.
    navidrome_artist_split: list[str] = [" / ", " feat. ", " feat ", " ft. ", " ft ", "; "]

    # Seconds between Library scans of the music folder (one also runs at startup); 0: none
    # after the startup scan, only on request.
    library_scan_interval: float = 3600

    module_discovery_enabled: bool = True
    module_downloader_enabled: bool = True
    module_importer_enabled: bool = True
    module_library_enabled: bool = True
    module_audio_editor_enabled: bool = True


settings = Settings()
