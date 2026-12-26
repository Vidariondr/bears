"""The smoke check's test data: synthetic sine tones generated with ffmpeg on every run, tagged
with made-up tags through Bears' own tag writer. Never real recordings, never committed.

Each Incoming track exists for one or more checks; the constants name them so the checks read
as what they test. How each one matches follows from `fake_sources.py`'s rules.
"""

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from bears.core.covers import CoverImage, write_front_cover
from bears.core.tags import TrackTags, write_tags
from bears.tests.smoke.fake_sources import solid_png

LONG_ARTIST = (
    "The Extraordinarily Long-Winded Philharmonic Orchestra and Choir of Somewhere Far Away"
)
LONG_TITLE = (
    "An Exceptionally Long Title for a Sine Wave That Goes On and On Without Any Natural Place "
    "to Break the Line"
)
# 200 characters with nowhere to break: must break inside the word, not widen the page.
LONG_UNBROKEN = "Sine" + "Wave" * 49


@dataclass(frozen=True)
class Track:
    filename: str
    frequency: int
    tags: TrackTags | None = None
    # PNG bytes to embed as the file's Embedded cover.
    embedded_cover: bytes | None = None

    @property
    def title(self) -> str:
        """What the Incoming list shows for this track before anything is changed."""
        # An untagged track has no tag to show, so the list shows its filename without the
        # extension or bracketed junk (only JUNK_FILENAME has any, all after " (").
        if self.tags and self.tags.title:
            return self.tags.title
        return Path(self.filename).stem.split(" (")[0]


# Seeded into the library before the app starts.
LIBRARY_TRACK = Track(
    "The Oscillators/Waveforms/01 - Pure Tone.mp3",
    440,
    TrackTags(title="Pure Tone", artist="The Oscillators", album="Waveforms", track=1),
)

# A second library album, with no cover at all: the Library shows its placeholder.
COVERLESS_LIBRARY_TRACK = Track(
    "Quiet Room/Hum/01 - Low Hum.mp3",
    330,
    TrackTags(title="Low Hum", artist="Quiet Room", album="Hum", track=1),
)

# A lossless library track the Audio editor saves a Trim of (and undoes it). Its guest is
# COVERLESS_LIBRARY_TRACK's artist with another case: the one artist Spelled two ways.
SPELLED_TWO_WAYS = "Quiet room"
TRIM_TRACK = Track(
    "Edit Bay/Splices/01 - Long Splice.flac",
    523,
    TrackTags(
        title="Long Splice",
        artist=f"Edit Bay feat. {SPELLED_TWO_WAYS}",
        album_artist="Edit Bay",
        album="Splices",
        track=1,
    ),
)

# A Scattered album: its two tracks sit in two sibling folders, so the Library offers Gather.
SCATTERED_TRACKS = (
    Track(
        "Drift Unit/Two Rooms/01 - First Room.mp3",
        370,
        TrackTags(title="First Room", artist="Drift Unit", album="Two Rooms", track=1),
    ),
    Track(
        "Drift Unit/Two Rooms (Extras)/02 - Second Room.mp3",
        392,
        TrackTags(title="Second Room", artist="Drift Unit", album="Two Rooms", track=2),
    ),
)

# An album whose file names its Release (`fake_releases.py` answers LINKED_MBID): linked from its
# tags, with one Missing track, LINKED_MISSING, which the Incoming LIBRARY_CANDIDATE fills.
LINKED_MBID = "00000000-0000-4000-8000-00000000beef"
LINKED_MISSING = "Carrier Two"
LINKED_MISSING_RECORDING = "smoke-linked-recording-2"
LINKED_TRACK = Track(
    "Signal Path/Carrier Waves/01 - Carrier One.mp3",
    415,
    TrackTags(
        title="Carrier One",
        artist="Signal Path",
        album="Carrier Waves",
        track=1,
        musicbrainz_albumid=LINKED_MBID,
    ),
)

# LIBRARY_TRACK's album has a Folder cover, which Navidrome shows before any Embedded cover.
FOLDER_COVER = "The Oscillators/Waveforms/folder.png"
FOLDER_COVER_SIZE = 500
FOLDER_COVER_PNG = solid_png((0x5A, 0x7D, 0x6B), FOLDER_COVER_SIZE)
# A Leftover folder: an album folder with only its old cover left in it.
LEFTOVER_FOLDER = "The Oscillators/Waveforms (Old)"
LEFTOVER_COVER = f"{LEFTOVER_FOLDER}/cover.png"

# A byte-for-byte copy of LIBRARY_TRACK: already in library → Replace anyway.
ALREADY_IN_LIBRARY = Track("The Oscillators - Pure Tone.mp3", 440, LIBRARY_TRACK.tags)
# Joins LIBRARY_TRACK's album as track 2: Existing album. Has its own Embedded cover, which
# embedded mode would keep; it's accepted in file mode, which keeps the Folder cover and clears it.
EMBEDDED_COVER_SIZE = 700
EXISTING_ALBUM = Track(
    "The Oscillators - Square Deal.flac",
    494,
    TrackTags(title="Square Deal", artist="The Oscillators", album="Waveforms", track=2),
    embedded_cover=solid_png((0x8E, 0x6C, 0x8A), EMBEDDED_COVER_SIZE),
)
# Plain Accept, which embeds its Candidate's cover; also switch Candidate and playback.
PLAIN_ACCEPT = Track(
    "Sine Collective - Four Forty.mp3",
    523,
    TrackTags(title="Four Forty", artist="Sine Collective", album="Test Tones", track=1),
)
# Reject → Undo, then manual edit → Save & Accept.
REJECT_THEN_EDIT = Track(
    "Sine Collective - Five Eighty.flac",
    587,
    TrackTags(title="Five Eighty", artist="Sine Collective", album="Test Tones", track=2),
)
LONG_NAMES = Track(
    "long names.mp3",
    659,
    TrackTags(title=LONG_TITLE, artist=LONG_ARTIST, album=LONG_UNBROKEN, track=1),
)
# Untagged junk filename: only the weak match-search hit. Manual search runs here.
JUNK_FILENAME = Track(
    "Some Artist - Untitled Song (Official Video) [HD].mp3",
    698,
)
# Untagged, and match search knows no "voice memo": no match found.
NO_MATCH = Track("voice memo 0042.mp3", 740)
# WAV can't hold tags: Accept is hidden.
WAV = Track("Rain - Field Recording.wav", 784)
# The linked album's Missing track (same recording id): a Library Candidate on top of its list.
LIBRARY_CANDIDATE = Track(
    "Signal Path - Carrier Two.mp3",
    466,
    TrackTags(
        title=LINKED_MISSING,
        artist="Signal Path",
        musicbrainz_trackid=LINKED_MISSING_RECORDING,
    ),
)

# Dropped into the import folder as one folder: one Incoming album (album-review 01); the files
# above sit directly in the import folder, so they stay single tracks.
INCOMING_ALBUM_FOLDER = "Drone Choir/Long Notes"
INCOMING_ALBUM = tuple(
    Track(
        f"{INCOMING_ALBUM_FOLDER}/{number:02d} - {title}.mp3",
        frequency,
        TrackTags(title=title, artist="Drone Choir", album="Long Notes", track=number),
    )
    for number, title, frequency in (
        (1, "Low Drone", 349),
        (2, "Middle Drone", 392),
        (3, "High Drone", 784),
    )
)

# The dropped folder's own cover image (any case, JPEG or PNG): the album's default cover, which
# Accept album embeds in every member (album-review 06).
INCOMING_ALBUM_COVER = f"{INCOMING_ALBUM_FOLDER}/Cover.png"
INCOMING_ALBUM_COVER_SIZE = 600
INCOMING_ALBUM_COVER_PNG = solid_png((0x6B, 0x5A, 0x7D), INCOMING_ALBUM_COVER_SIZE)

INCOMING = (
    *INCOMING_ALBUM,
    ALREADY_IN_LIBRARY,
    EXISTING_ALBUM,
    PLAIN_ACCEPT,
    REJECT_THEN_EDIT,
    LONG_NAMES,
    JUNK_FILENAME,
    NO_MATCH,
    WAV,
    LIBRARY_CANDIDATE,
)

# Every track seeded into the library.
LIBRARY = (LIBRARY_TRACK, COVERLESS_LIBRARY_TRACK, *SCATTERED_TRACKS, LINKED_TRACK, TRIM_TRACK)

SECONDS = 6


def _tone(frequency: int, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-loglevel", "error", "-nostdin", "-y",
            "-f", "lavfi", "-i", f"sine=frequency={frequency}:duration={SECONDS}",
            "-map_metadata", "-1", "-fflags", "+bitexact", "-flags:a", "+bitexact",
            str(dest),
        ],
        check=True,
    )  # fmt: skip


def make_track(track: Track, dest: Path) -> None:
    """Generate `track` at `dest`: its tone, then its tags and Embedded cover, if any."""
    _tone(track.frequency, dest)
    if track.tags is not None:
        write_tags(dest, track.tags)
    if track.embedded_cover is not None:
        write_front_cover(dest, CoverImage.from_bytes(track.embedded_cover))


def generate(import_dir: Path, library_dir: Path) -> None:
    """Fill both (empty) folders: every LIBRARY track in the library, every Incoming track in
    the import folder."""
    for track in LIBRARY:
        make_track(track, library_dir / track.filename)
    (library_dir / FOLDER_COVER).write_bytes(FOLDER_COVER_PNG)
    (library_dir / LEFTOVER_COVER).parent.mkdir(parents=True)
    (library_dir / LEFTOVER_COVER).write_bytes(FOLDER_COVER_PNG)
    for track in INCOMING:
        dest = import_dir / track.filename
        if track is ALREADY_IN_LIBRARY:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(library_dir / LIBRARY_TRACK.filename, dest)
        else:
            make_track(track, dest)
    (import_dir / INCOMING_ALBUM_COVER).write_bytes(INCOMING_ALBUM_COVER_PNG)
