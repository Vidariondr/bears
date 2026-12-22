"""Which Soulseek file a request downloads: the search text, the files that qualify (title words,
near-miss versions, length, the quality floor and ceiling) and their ranking.

Driven through `soulseek_search.find_candidates` against the fake slskd (`conftest.py`), which
answers from search responses recorded from the real Soulseek network (ticket 03: "Akon
Bananza", "Akon, Snoop Dogg I Wanna Love You", "Hello", and "Adele Hello", which got no
responses at all) or from one recorded file renamed for a case."""

import copy
import itertools

import pytest

from bears.modules.downloader import downloader_settings, soulseek_search, store
from bears.modules.downloader.models import DownloaderAttempt, DownloaderRequest
from bears.tests.http_wire import recorded


def target(title: str, artist: str = "Pixies", duration: float | None = None, **more):
    values = {"album": None, "recording_id": None, "album_key": None} | more
    return store.Target(
        id=999, download_request_id=999, artist=artist, title=title, duration=duration, **values
    )


def response(peer: str, *files: dict, free_slot: bool = True, speed: int = 1_000_000) -> dict:
    """A search response from `peer`, in the recorded shape (BigBob22's, "a-ha Take On Me")."""
    reply = copy.deepcopy(recorded("slskd/search_responses")[0])
    reply |= {
        "username": peer,
        "hasFreeUploadSlot": free_slot,
        "uploadSpeed": speed,
        "files": list(files),
        "fileCount": len(files),
    }
    return reply


def file(filename: str, **fields) -> dict:
    """The recorded MP3 320 (228 s), renamed; `fields` replace or (None) drop slskd's fields."""
    shared = copy.deepcopy(recorded("slskd/search_responses")[0]["files"][0])
    shared["filename"] = filename
    for key, value in fields.items():
        if value is None:
            shared.pop(key, None)
        else:
            shared[key] = value
    return shared


def flac(filename: str, bit_depth: int = 16, **fields) -> dict:
    return file(filename, bitRate=None, isVariableBitRate=None, bitDepth=bit_depth, **fields)


@pytest.fixture
async def search(session_maker, slskd, fake_clock):
    """`find_candidates` for a target, nothing tried yet; returns the files' (peer, name)."""

    async def _search(for_target) -> list[tuple[str, str]]:
        found = await soulseek_search.find_candidates(for_target, set())
        return [(c.peer, c.name) for c in found]

    return _search


# --- Near-miss versions and other songs ---------------------------------------------------------


@pytest.mark.parametrize(
    ("title", "artist", "filename", "qualifies"),
    [
        # Must not match.
        ("Hey", "Pixies", "Pixies\\Doolittle\\Hey (Live).mp3", False),
        ("Song", "Blur", "Blur\\Blur\\Song Two.mp3", False),
        ("Vol. 2", "Pixies", "Pixies\\Vol\\Vol. 1.mp3", False),
        ("Hyperballad", "Björk", "Björk\\Post\\Hyperballad (Brodsky Quartet).mp3", False),
        ("Hey", "Pixies", "Pixies\\Doolittle\\Hey (Instrumental).mp3", False),
        ("Hey", "Pixies", "Pixies\\Doolittle\\Hey - Acoustic.mp3", False),
        ("Hey", "Pixies", "Pixies\\Karaoke\\Pixies - Hey [Karaoke].mp3", False),
        ("Hey", "Pixies", "Pixies\\Covers\\Hey (Pixies Cover).mp3", False),
        ("Hey", "Pixies", "Pixies\\Promo\\Hey (Radio Edit).mp3", False),
        ("Hey", "Pixies", "Pixies\\Doolittle\\Hey (Remix).mp3", False),
        ("Hey (Remix)", "Pixies", "Pixies\\Doolittle\\07 - Hey.mp3", False),
        ("Hey", "Pixies", "Pixies\\Doolittle\\Hey (Clean).mp3", False),
        # Must match.
        ("Hey", "Pixies", "Pixies\\Doolittle\\07 - Hey.flac", True),
        ("Hey", "Pixies", "Music\\Pixies - Hey [2004 remaster].mp3", True),
        ("Hey (Remix)", "Pixies", "Pixies\\Remixes\\03 - Hey (Remix).mp3", True),
        ("Hey", "Pixies", "Music\\pixies-doolittle-07-hey_(explicit).mp3", True),
        ("Hey", "Pixies", "Pixies\\Doolittle\\07 - Hey (feat. Someone).mp3", True),
        ("HÉY", "Pixies", "Pixies\\Doolittle\\07 - hey.mp3", True),
        ("Vol. 2", "Pixies", "Pixies\\Vol\\Vol. 2.mp3", True),
    ],
)
async def test_a_file_qualifies_only_when_its_name_names_the_requested_song(
    search, slskd, title, artist, filename, qualifies
):
    slskd.responses = [response("peer", file(filename))]

    found = await search(target(title, artist))

    assert bool(found) is qualifies


async def test_real_results_for_a_song_keep_its_versions_out(search, slskd):
    slskd.responses = recorded("slskd/search_responses_akon_bananza")

    found = await search(target("Bananza (Belly Dancer)", "Akon", 240.5, album="Trouble"))

    # Left out: "Belly Dancer (Bananza) (Remix)", "(Dvj Marcos Cabrera Xtendz)", "(PO Clean
    # Edit)", "(Instrumental)".
    assert found == [
        ("kfs86", "103-akon-bananza_(belly_dancer).flac"),
        ("nQffe", "Akon - Trouble (2003) - 03 - Bananza (Belly Dancer) @carepear.flac"),
        ("PretaxEmu87", "1-03 Bananza (Belly Dancer).mp3"),
    ]


async def test_a_title_that_is_itself_a_remix_wants_the_remix(search, slskd):
    slskd.responses = recorded("slskd/search_responses_i_wanna_love_you")
    await downloader_settings.set_quality_range("lower", "flac-24")

    found = await search(target("I Wanna Love You (remix)", "Akon, Snoop Dogg", 277.9))

    # Not the original "008.Akon ft. Snoop Dogg - I Wanna Love You.mp3" (one copy has no length
    # to tell it apart), nor "[Karaoke]".
    assert found == [
        ("electron2", "21 - Akon ft. Snoop Dogg & Tego Calderón - I Wanna Love You (remix).flac")
    ]


async def test_a_file_far_from_the_requests_length_doesnt_qualify(search, slskd):
    slskd.responses = [
        response("a", file("Pixies\\Doolittle\\07 - Hey.mp3", length=200)),
        response("b", file("Pixies\\Doolittle\\07 - Hey.mp3", length=190)),
        response("c", file("Pixies\\Doolittle\\07 - Hey.mp3", length=None)),
    ]

    found = await search(target("Hey", duration=201))

    assert [peer for peer, _ in found] == ["a", "c"]


async def test_files_that_arent_audio_dont_qualify(search, slskd):
    slskd.responses = [response("a", file("Pixies\\Doolittle\\07 - Hey.lrc", extension=""))]

    assert await search(target("Hey")) == []


# --- The search text and the title-only retry ---------------------------------------------------


async def test_the_search_leaves_out_credits_and_bracketed_or_dashed_suffixes(search, slskd):
    slskd.responses = recorded("slskd/search_responses_akon_bananza")

    await search(
        target("Bananza (Belly Dancer) [feat. Someone] - 2004 Remaster", "Akon featuring X")
    )

    assert slskd.searches == ["Akon Bananza"]


async def test_the_search_leaves_out_an_unbracketed_credit(search, slskd):
    slskd.responses = []

    await search(target("Hey ft. Someone", "Pixies"))

    assert slskd.searches == ["Pixies Hey", "Hey"]


async def test_when_nothing_qualifies_the_title_alone_is_searched_once_more(search, slskd):
    # The real Soulseek network answered "Adele Hello" with nothing, "Hello" with 250 peers.
    slskd.responses_for = {
        "Adele Hello": recorded("slskd/search_responses_adele_hello"),
        "Hello": recorded("slskd/search_responses_hello"),
    }

    found = await search(target("Hello", "Adele", 296.2, album="25"))

    assert slskd.searches == ["Adele Hello", "Hello"]
    # Not Klaypex's "03 - Hello" nor Eldredge Jackson's "04 - Hello", both nearly 5 minutes too.
    assert found == [("romo12", "01 - Hello.flac"), ("raydeeoo", "01 - Hello.flac")]


async def test_one_search_is_enough_when_files_qualify(search, slskd):
    slskd.responses = recorded("slskd/search_responses_akon_bananza")

    await search(target("Bananza (Belly Dancer)", "Akon", 240.5))

    assert slskd.searches == ["Akon Bananza"]


async def test_a_file_already_tried_is_left_out(session_maker, slskd, fake_clock):
    slskd.responses = recorded("slskd/search_responses_akon_bananza")
    first = "Shared\\LOSSLESS\\A-Z\\A\\Akon-Trouble-Deluxe_Edition-2CD-FLAC-2005-PERFECT\\"
    tried = {("kfs86", first + "103-akon-bananza_(belly_dancer).flac")}

    found = await soulseek_search.find_candidates(
        target("Bananza (Belly Dancer)", "Akon", 240.5), tried
    )

    assert [c.peer for c in found] == ["nQffe", "PretaxEmu87"]


# --- Quality ------------------------------------------------------------------------------------

HEY = "Pixies\\Doolittle\\07 - Hey."


@pytest.mark.parametrize(
    ("shared", "rung"),
    [
        (flac(HEY + "flac", bit_depth=24), "flac-24"),
        (flac(HEY + "flac", bit_depth=16), "flac-16"),
        (flac(HEY + "flac", bit_depth=None), "flac-16"),  # unknown: the lowest FLAC rung
        (flac(HEY + "wav", bit_depth=16), "lossless"),
        (flac(HEY + "m4a", bit_depth=16), "lossless"),  # ALAC
        (file(HEY + "mp3", bitRate=320, isVariableBitRate=False), "mp3-320"),
        (file(HEY + "mp3", bitRate=245, isVariableBitRate=True), "mp3-v0"),
        (file(HEY + "m4a", bitRate=256, isVariableBitRate=None), "lossy-256"),
        (file(HEY + "opus", bitRate=256, isVariableBitRate=True), "lossy-256"),
        (file(HEY + "mp3", bitRate=256, isVariableBitRate=False), "mp3-256"),
        (file(HEY + "mp3", bitRate=190, isVariableBitRate=True), "lower"),
        (file(HEY + "mp3", bitRate=192, isVariableBitRate=False), "192"),
        (file(HEY + "ogg", bitRate=192, isVariableBitRate=None), "192"),
        (file(HEY + "mp3", bitRate=128, isVariableBitRate=False), "lower"),
        (file(HEY + "mp3", bitRate=None, isVariableBitRate=None), "lower"),  # unknown
    ],
)
async def test_a_files_place_on_the_quality_scale(search, slskd, shared, rung):
    slskd.responses = [response("peer", shared)]
    await downloader_settings.set_quality_range(rung, rung)

    assert len(await search(target("Hey"))) == 1


async def test_files_outside_the_default_range_are_ignored_and_the_best_comes_first(search, slskd):
    slskd.responses = [
        response("v0", file(HEY + "mp3", bitRate=245, isVariableBitRate=True)),
        response("mp3-256", file(HEY + "mp3", bitRate=256, isVariableBitRate=False)),
        response("flac-24", flac(HEY + "flac", bit_depth=24)),
        response("mp3-320", file(HEY + "mp3", bitRate=320, isVariableBitRate=False)),
        response("flac-16", flac(HEY + "flac", bit_depth=16)),
    ]

    found = await search(target("Hey"))

    # Default range: FLAC 16-bit down to MP3 V0.
    assert [peer for peer, _ in found] == ["flac-16", "mp3-320", "v0"]


async def test_a_quality_range_set_in_settings_is_used(client, slskd, fake_clock):
    slskd.responses = [
        response("flac-24", flac(HEY + "flac", bit_depth=24)),
        response("flac-16", flac(HEY + "flac", bit_depth=16)),
        response("mp3-320", file(HEY + "mp3", bitRate=320, isVariableBitRate=False)),
    ]
    response_ = await client.put(
        "/api/downloader/settings/quality",
        json={"quality_floor": "flac-16", "quality_ceiling": "flac-24"},
    )
    assert response_.status_code == 200, response_.text

    found = await soulseek_search.find_candidates(target("Hey"), set())

    assert [c.peer for c in found] == ["flac-24", "flac-16"]


# --- Quality settings ---------------------------------------------------------------------------


async def test_the_quality_settings_default_to_flac_16_bit_down_to_mp3_v0(client):
    response_ = await client.get("/api/downloader/settings/quality")

    assert response_.status_code == 200
    body = response_.json()
    assert (body["quality_ceiling"], body["quality_floor"]) == ("flac-16", "mp3-v0")
    assert [choice["label"] for choice in body["quality_scale"]] == [
        "FLAC 24-bit",
        "FLAC 16-bit",
        "Other lossless (ALAC, WAV)",
        "MP3 320",
        "MP3 V0",
        "AAC, Opus or Vorbis 256 kbps or more",
        "MP3 256",
        "192 kbps or more (MP3 V2)",
        "Lower (MP3 128)",
    ]


async def test_saved_quality_settings_are_kept(client):
    saved = await client.put(
        "/api/downloader/settings/quality",
        json={"quality_floor": "192", "quality_ceiling": "mp3-320"},
    )
    response_ = await client.get("/api/downloader/settings/quality")

    assert saved.status_code == 200
    assert saved.json()["quality_floor"] == "192"
    assert (response_.json()["quality_floor"], response_.json()["quality_ceiling"]) == (
        "192",
        "mp3-320",
    )


async def test_the_floor_can_equal_the_ceiling(client):
    response_ = await client.put(
        "/api/downloader/settings/quality",
        json={"quality_floor": "mp3-320", "quality_ceiling": "mp3-320"},
    )

    assert response_.status_code == 200


async def test_a_floor_above_the_ceiling_is_refused_and_nothing_changes(client):
    response_ = await client.put(
        "/api/downloader/settings/quality",
        json={"quality_floor": "flac-24", "quality_ceiling": "mp3-320"},
    )

    assert response_.status_code == 422
    assert response_.json()["detail"] == (
        "The lowest quality can't be better than the highest quality."
    )
    body = (await client.get("/api/downloader/settings/quality")).json()
    assert (body["quality_floor"], body["quality_ceiling"]) == ("mp3-v0", "flac-16")


async def test_a_quality_off_the_scale_is_refused(client):
    response_ = await client.put(
        "/api/downloader/settings/quality",
        json={"quality_floor": "mp3-64", "quality_ceiling": "flac-16"},
    )

    assert response_.status_code == 422
    assert response_.json()["detail"] == "That quality isn't one of the choices."


# --- Ranking ------------------------------------------------------------------------------------


async def test_among_equal_quality_a_free_upload_slot_then_upload_speed_come_first(search, slskd):
    slskd.responses = [
        response("busy-fast", file(HEY + "mp3"), free_slot=False, speed=9_000_000),
        response("free-slow", file(HEY + "mp3"), free_slot=True, speed=1_000_000),
        response("free-fast", file(HEY + "mp3"), free_slot=True, speed=5_000_000),
    ]

    found = await search(target("Hey"))

    assert [peer for peer, _ in found] == ["free-fast", "free-slow", "busy-fast"]


async def test_then_the_length_closer_to_the_duration_comes_first(search, slskd):
    slskd.responses = [
        response(
            "peer",
            file("Pixies\\A\\07 - Hey.mp3", length=209),
            file("Pixies\\B\\07 - Hey.mp3", length=201),
            file("Pixies\\C\\07 - Hey.mp3", length=196),
        )
    ]

    found = await soulseek_search.find_candidates(target("Hey", duration=200), set())

    assert [c.filename for c in found] == [
        "Pixies\\B\\07 - Hey.mp3",
        "Pixies\\C\\07 - Hey.mp3",
        "Pixies\\A\\07 - Hey.mp3",
    ]


_request_ids = itertools.count(1)


async def earlier_request(session_maker, peer: str, filename: str, **row) -> None:
    """An earlier request of an album whose track came from `peer`'s `filename`."""
    now = store.now()
    values = {
        "download_request_id": next(_request_ids),
        "artist": "Pixies",
        "title": "Debaser",
        "origin": "missing",
        "state": "sent",
        "created_at": now,
        "updated_at": now,
    } | row
    async with session_maker() as session:
        request = DownloaderRequest(**values)
        session.add(request)
        await session.flush()
        session.add(
            DownloaderAttempt(
                request_id=request.id, source="soulseek", peer=peer, file=filename, created_at=now
            )
        )
        await session.commit()


THREE_PEERS = [
    response("fast", file("Pixies\\Doolittle\\07 - Hey.mp3"), speed=9_000_000),
    response("album", file("Music\\Pixies\\Doolittle\\07 - Hey.mp3"), free_slot=False, speed=10),
    response("other-folder", file("Music\\Pixies\\Best Of\\03 - Hey.mp3"), speed=8_000_000),
]


async def test_the_peer_and_folder_an_earlier_track_of_the_album_came_from_come_first(
    session_maker, search, slskd
):
    await earlier_request(
        session_maker, "album", "Music\\Pixies\\Doolittle\\01 - Debaser.mp3", album_key="k1"
    )
    await earlier_request(
        session_maker, "other-folder", "Music\\Pixies\\Doolittle\\02 - Tame.mp3", album_key="k1"
    )
    slskd.responses = THREE_PEERS

    found = await search(target("Hey", album_key="k1"))

    assert [peer for peer, _ in found] == ["album", "fast", "other-folder"]


async def test_another_albums_peer_gets_no_preference(session_maker, search, slskd):
    await earlier_request(
        session_maker, "album", "Music\\Pixies\\Doolittle\\01 - Debaser.mp3", album_key="k2"
    )
    slskd.responses = THREE_PEERS

    found = await search(target("Hey", album_key="k1"))

    assert [peer for peer, _ in found] == ["fast", "other-folder", "album"]


async def test_for_discovery_the_same_album_is_the_same_artist_and_album_text(
    session_maker, search, slskd
):
    await earlier_request(
        session_maker,
        "album",
        "Music\\Pixies\\Doolittle\\01 - Debaser.mp3",
        origin="discovery",
        album="DOOLITTLE",
        state="downloading",
    )
    slskd.responses = THREE_PEERS

    found = await search(target("Hey", album="Doolittle"))

    assert [peer for peer, _ in found] == ["album", "fast", "other-folder"]


async def test_a_failed_earlier_request_gets_no_preference(session_maker, search, slskd):
    await earlier_request(
        session_maker,
        "album",
        "Music\\Pixies\\Doolittle\\01 - Debaser.mp3",
        album_key="k1",
        state="failed",
    )
    slskd.responses = THREE_PEERS

    found = await search(target("Hey", album_key="k1"))

    assert [peer for peer, _ in found] == ["fast", "other-folder", "album"]
