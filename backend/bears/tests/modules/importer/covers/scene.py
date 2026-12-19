"""The shared scene for the cover tests: one Incoming track ("p1", track.mp3 in the import folder)
whose Candidates all add it to Pixies / Doolittle, and the cover images involved."""

EXISTING = b"\x89PNG\r\n\x1a\n" + b"the file's own cover" * 10
FROM_ITUNES = b"\xff\xd8\xff\xe0" + b"itunes cover" * 10
FROM_DEEZER = b"\xff\xd8\xff\xe0" + b"deezer cover" * 10
FOLDER = b"\xff\xd8\xff\xe0" + b"the album's folder cover" * 10
BACK = b"\x89PNG\r\n\x1a\n" + b"back cover" * 10

CANDIDATES = [
    {
        "id": "itunes",
        "source": "itunes",
        "confidence": 0.8,
        "title": "Wave of Mutilation",
        "artist": "Pixies",
        "album": "Doolittle",
        "album_artist": "Pixies",
        "track": 3,
        "cover_url": "https://covers.test/itunes.jpg",
    },
    {
        "id": "deezer",
        "source": "deezer",
        "confidence": 0.7,
        "title": "Wave of Mutilation",
        "artist": "Pixies",
        "album": "Doolittle",
        "album_artist": "Pixies",
        "track": 3,
        "cover_url": "https://covers.test/deezer.jpg",
    },
    {
        "id": "tags-only",
        "source": "tags-only",
        "confidence": 0.1,
        "title": "Wave of Mutilation",
        "artist": "Pixies",
        "album": "Doolittle",
        "album_artist": "Pixies",
        "track": 3,
    },
]
TARGET = ("Pixies", "Doolittle", "03 - Wave of Mutilation.mp3")
ALBUM = ("Pixies", "Doolittle")


async def accept(client, candidate_id="itunes"):
    return await client.post("/api/importer/pending/p1/accept", json={"candidate_id": candidate_id})


def album_files(library_dir) -> set[str]:
    return {p.name for p in library_dir.joinpath(*ALBUM).iterdir()}
