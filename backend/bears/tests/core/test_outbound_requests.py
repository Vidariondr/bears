"""Every outbound client in core, as its request actually goes over the wire (through the
`http_wire` fixture, `bears.tests.http_wire`): method, URL, the raw query string where encoding
matters, and required headers. What a service does with the reply is the callers' tests' job."""

import asyncio
import hashlib
import traceback
from pathlib import Path
from typing import get_args
from urllib.parse import parse_qs

import httpx
import pytest

from bears.core import http, version
from bears.core.covers import CoverDownloadError, CoverImage, download_cover
from bears.core.metadata_apis import acoustid, deezer, discogs, itunes, musicbrainz
from bears.core.navidrome_client import NavidromeClient, NavidromeError

JPEG = b"\xff\xd8\xff\xe0" + b"jpeg body" * 10


def _query(request: httpx.Request) -> dict[str, list[str]]:
    return parse_qs(request.url.query.decode())


def _endpoint(request: httpx.Request) -> str:
    return f"{request.method} {request.url.scheme}://{request.url.host}{request.url.path}"


# --- The seam itself ------------------------------------------------------------------------


def test_only_the_seam_makes_an_httpx_client():
    backend = Path(http.__file__).parents[1]
    makers = [
        path.relative_to(backend).as_posix()
        for path in backend.rglob("*.py")
        if "tests" not in path.relative_to(backend).parts
        and "httpx.AsyncClient(" in path.read_text()
    ]
    assert makers == ["core/http.py"]


@pytest.mark.parametrize("service", get_args(http.Service))
async def test_every_client_goes_through_the_proxy_set_in_the_environment(service, monkeypatch):
    # httpx reads HTTPS_PROXY only for a client made without its own transport (the pacing once
    # broke this, issue 16). A stand-in proxy on localhost records what each client asks it.
    asked: list[bytes] = []

    async def proxy(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        asked.append(await reader.readline())
        writer.close()

    server = await asyncio.start_server(proxy, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    monkeypatch.setenv("HTTPS_PROXY", f"http://127.0.0.1:{port}")
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    http.set_transport(None)  # real HTTP, toward the stand-in proxy
    async with server, http.client(service) as client:
        with pytest.raises(httpx.HTTPError):
            await client.get("https://service.example/ping")

    assert asked == [b"CONNECT service.example:443 HTTP/1.1\r\n"]


async def test_a_request_with_no_reply_set_never_reaches_the_network(http_wire):
    with pytest.raises(httpx.ConnectError, match="offline"):
        await itunes.search("anything")

    # The fixture would fail this test for it; here it's the point, so forget it.
    assert [r.url.host for r in http_wire.unanswered] == ["itunes.apple.com"]
    http_wire.unanswered.clear()


# --- AcoustID -------------------------------------------------------------------------------


async def test_acoustid_lookup_asks_for_recordings_and_releasegroups(http_wire, monkeypatch):
    monkeypatch.setattr(acoustid.settings, "acoustid_user_key", "testuserkey")
    http_wire.respond({"status": "ok", "results": []})

    reply = await acoustid.lookup_fingerprint("AQAAfingerprint", 181)

    assert reply == {"status": "ok", "results": []}
    request = http_wire.request
    assert _endpoint(request) == "GET https://api.acoustid.org/v2/lookup"
    # As AcoustID reads it: a "+" separates meta values; "%2B" would make one unknown value.
    assert "meta=recordings+releasegroups" in request.url.query.decode()
    # Both keys as headers, so neither ends up in a server or proxy log.
    assert request.headers["Acoustid-App-Key"] == "RW6FiSuHEm"
    assert request.headers["Acoustid-User-Key"] == "testuserkey"
    assert _query(request) == {
        "fingerprint": ["AQAAfingerprint"],
        "duration": ["181"],
        "meta": ["recordings releasegroups"],
        "format": ["json"],
    }


# --- MusicBrainz ----------------------------------------------------------------------------


@pytest.fixture
def contact(monkeypatch):
    monkeypatch.setattr(http.settings, "app_contact", "bears@example.test")


async def test_musicbrainz_recording_lookup(http_wire, contact):
    http_wire.respond({"id": "mb-1"})

    assert await musicbrainz.lookup_recording("mb-1") == {"id": "mb-1"}

    request = http_wire.request
    assert _endpoint(request) == "GET https://musicbrainz.org/ws/2/recording/mb-1"
    # httpx sends the "+" as "%2B"; MusicBrainz accepts either (checked 2026-12-17, issue 18).
    assert request.url.query.decode() == (
        "fmt=json&inc=releases%2Bartist-credits%2Bmedia%2Brelease-groups"
    )
    assert request.headers["User-Agent"] == f"Bears/{version.VERSION} ( bears@example.test )"


async def test_musicbrainz_release_lookup_asks_for_the_whole_tracklist(http_wire, contact):
    http_wire.respond({"id": "rel-1"})

    assert await musicbrainz.lookup_release("rel-1") == {"id": "rel-1"}

    request = http_wire.request
    assert _endpoint(request) == "GET https://musicbrainz.org/ws/2/release/rel-1"
    assert _query(request) == {
        "fmt": ["json"],
        "inc": ["recordings+isrcs+artist-credits+media+release-groups"],
    }
    assert request.headers["User-Agent"] == f"Bears/{version.VERSION} ( bears@example.test )"


@pytest.mark.parametrize(
    ("call", "path"),
    [
        (musicbrainz.search_releases, "/ws/2/release"),
        (musicbrainz.search_recordings, "/ws/2/recording"),
    ],
)
async def test_musicbrainz_searches(http_wire, contact, call, path):
    http_wire.respond({"count": 0})

    await call("Pixies Doolittle", 24)

    request = http_wire.request
    assert _endpoint(request) == f"GET https://musicbrainz.org{path}"
    assert _query(request) == {"query": ["Pixies Doolittle"], "limit": ["24"], "fmt": ["json"]}
    assert request.headers["User-Agent"] == f"Bears/{version.VERSION} ( bears@example.test )"


async def test_musicbrainz_user_agent_without_a_contact_names_the_project(http_wire, monkeypatch):
    monkeypatch.setattr(http.settings, "app_contact", "")
    http_wire.respond({})

    await musicbrainz.search_recordings("x")

    assert http_wire.request.headers["User-Agent"] == (
        f"Bears/{version.VERSION} ( https://github.com/Vidariondr/bears )"
    )


async def test_only_musicbrainz_gets_the_bears_user_agent(http_wire, contact):
    http_wire.respond({})

    await itunes.search("x")

    assert "Bears" not in http_wire.request.headers["User-Agent"]


# --- iTunes ---------------------------------------------------------------------------------


@pytest.mark.parametrize("entity", ["song", "album"])
async def test_itunes_search(http_wire, entity):
    http_wire.respond({"resultCount": 0, "results": []})

    await itunes.search("Pixies Doolittle", entity)

    request = http_wire.request
    assert _endpoint(request) == "GET https://itunes.apple.com/search"
    assert _query(request) == {"term": ["Pixies Doolittle"], "entity": [entity]}


# --- Deezer ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("call", "path"),
    [(deezer.search_track, "/search/track"), (deezer.search_album, "/search/album")],
)
async def test_deezer_searches(http_wire, call, path):
    http_wire.respond({"data": []})

    await call("Pixies Doolittle")

    request = http_wire.request
    assert _endpoint(request) == f"GET https://api.deezer.com{path}"
    assert _query(request) == {"q": ["Pixies Doolittle"]}


async def test_deezer_playlist(http_wire):
    http_wire.respond({"id": 908622995})

    await deezer.get_playlist("908622995")

    request = http_wire.request
    assert _endpoint(request) == "GET https://api.deezer.com/playlist/908622995"
    assert request.url.query == b""


async def test_deezer_album(http_wire):
    http_wire.respond({"id": 14879699, "title": "OK Computer"})

    assert (await deezer.get_album("14879699"))["title"] == "OK Computer"

    assert _endpoint(http_wire.request) == "GET https://api.deezer.com/album/14879699"


async def test_deezer_album_tracks_follow_the_next_page_past_the_first(http_wire):
    # Deezer pages an album's tracks (25 by default); Bears asks for 200 and follows `next`.
    def reply(request: httpx.Request) -> httpx.Response:
        index = int(_query(request).get("index", ["0"])[0])
        if index == 0:
            data = [{"id": n, "track_position": n} for n in range(1, 201)]
            nxt = "https://api.deezer.com/album/7/tracks?limit=200&index=200"
            return httpx.Response(200, json={"data": data, "total": 230, "next": nxt})
        data = [{"id": n, "track_position": n} for n in range(201, 231)]
        return httpx.Response(200, json={"data": data, "total": 230})

    http_wire.respond(reply)

    tracks = await deezer.get_album_tracks("7")

    assert [t["id"] for t in tracks] == list(range(1, 231))
    first, second = http_wire.requests
    assert _endpoint(first) == "GET https://api.deezer.com/album/7/tracks"
    assert _query(first) == {"limit": ["200"]}
    assert _query(second) == {"limit": ["200"], "index": ["200"]}


async def test_deezer_artist_albums_stop_following_a_next_that_never_ends(http_wire):
    # A `next` that points back at itself would page for ever; Bears stops after 20 pages
    # (2000 releases at 100 a page, far past any real discography) with what it has.
    def reply(request: httpx.Request) -> httpx.Response:
        nxt = "https://api.deezer.com/artist/9/albums?limit=100&index=100"
        return httpx.Response(200, json={"data": [{"id": 1}], "next": nxt})

    http_wire.respond(reply)

    releases = await deezer.get_artist_albums(9)

    assert len(http_wire.requests) == 20
    assert len(releases) == 20


async def test_deezer_errors_arrive_as_200_and_raise(http_wire):
    http_wire.respond({"error": {"type": "DataException", "message": "no data", "code": 800}})

    with pytest.raises(deezer.DeezerError, match="no data"):
        await deezer.get_album_tracks("0")


# --- Discogs --------------------------------------------------------------------------------


async def test_discogs_release_search_carries_the_token_and_a_descriptive_user_agent(
    http_wire, contact, monkeypatch
):
    monkeypatch.setattr(discogs.settings, "discogs_token", "tok-123")
    http_wire.respond({"results": []})

    await discogs.search_releases("Pixies Doolittle", 16)

    request = http_wire.request
    assert _endpoint(request) == "GET https://api.discogs.com/database/search"
    assert _query(request) == {"q": ["Pixies Doolittle"], "type": ["release"], "per_page": ["16"]}
    assert request.headers["Authorization"] == "Discogs token=tok-123"
    assert request.headers["User-Agent"] == f"Bears/{version.VERSION} ( bears@example.test )"


async def test_discogs_requests_without_a_contact_carry_the_default_user_agent(
    http_wire, monkeypatch
):
    # Discogs asks every application for a unique User-Agent (launch 07): with no
    # BEARS_APP_CONTACT it names Bears' project page.
    monkeypatch.setattr(discogs.settings, "discogs_token", "tok-123")
    monkeypatch.setattr(http.settings, "app_contact", "")
    http_wire.respond({"results": []})

    await discogs.search_releases("Pixies Doolittle", 16)

    assert http_wire.request.headers["User-Agent"] == (
        f"Bears/{version.VERSION} ( https://github.com/Vidariondr/bears )"
    )


# --- Cover downloads ------------------------------------------------------------------------


async def test_cover_download_follows_redirects_to_the_image(http_wire):
    # The Cover Art Archive answers a front-cover URL with a redirect to archive.org.
    def reply(request: httpx.Request) -> httpx.Response:
        if request.url.host == "coverartarchive.org":
            return httpx.Response(307, headers={"Location": "https://archive.org/front.jpg"})
        return httpx.Response(200, content=JPEG)

    http_wire.respond(reply)

    image = await download_cover("https://coverartarchive.org/release/rel-1/front-1200")

    assert image == CoverImage.from_bytes(JPEG)
    assert [_endpoint(r) for r in http_wire.requests] == [
        "GET https://coverartarchive.org/release/rel-1/front-1200",
        "GET https://archive.org/front.jpg",
    ]


@pytest.mark.parametrize(
    "target",
    [
        "http://127.0.0.1:8000/api/settings",
        "http://[::1]/",
        "http://192.168.1.10/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://100.100.1.2:4533/rest/ping",  # shared CGNAT space: a Tailscale address
        "http://host.docker.internal:4533/rest/ping",
        "http://intranet.example/cover.jpg",  # a name resolving to a private address
    ],
)
async def test_a_cover_link_never_reaches_a_local_or_private_address(
    http_wire, monkeypatch, target
):
    # "Cover from a link" fetches whatever URL it's given, redirects included: checked on each
    # hop, so a public page can't bounce Bears onto its own host or network.
    async def resolve(host: str) -> list[str]:
        return ["10.0.0.5"] if host == "intranet.example" else ["93.184.215.14"]

    monkeypatch.setattr(http, "resolve_host", resolve)

    def reply(request: httpx.Request) -> httpx.Response:
        if request.url.host == "covers.example":
            return httpx.Response(302, headers={"Location": target})
        return httpx.Response(200, content=JPEG)

    http_wire.respond(reply)

    with pytest.raises(CoverDownloadError, match="private network"):
        await download_cover("https://covers.example/front.jpg")
    with pytest.raises(CoverDownloadError, match="private network"):
        await download_cover(target)

    assert [r.url.host for r in http_wire.requests] == ["covers.example"]


# --- Navidrome ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("call", "endpoint"),
    [
        (NavidromeClient.ping, "ping"),
        (NavidromeClient.start_scan, "startScan"),
        (NavidromeClient.get_scan_status, "getScanStatus"),
    ],
)
async def test_navidrome_calls_carry_subsonic_token_auth(http_wire, call, endpoint):
    http_wire.respond({"subsonic-response": {"status": "ok", "scanStatus": {"scanning": False}}})
    client = NavidromeClient("http://navidrome.test:4533/", "admin", "secret")

    await call(client)

    request = http_wire.request
    # The configured address, port kept and its trailing slash not doubled.
    assert request.method == "GET"
    assert str(request.url).startswith(f"http://navidrome.test:4533/rest/{endpoint}?")
    query = _query(request)
    salt = query.pop("s")[0]
    # Subsonic token auth: md5(password + salt), never the password itself.
    assert query == {
        "u": ["admin"],
        "t": [hashlib.md5(f"secret{salt}".encode()).hexdigest()],
        "v": ["1.16.1"],
        "c": ["bears"],
        "f": ["json"],
    }
    assert "secret" not in str(request.url)


@pytest.mark.parametrize("scanning", [True, False])
async def test_navidrome_scan_status_reads_whether_a_scan_is_running(http_wire, scanning):
    # Navidrome 0.65's getScanStatus reply (Subsonic 1.15+), trimmed to the fields Bears reads.
    http_wire.respond(
        {
            "subsonic-response": {
                "status": "ok",
                "version": "1.16.1",
                "scanStatus": {"scanning": scanning, "count": 120, "folderCount": 12},
            }
        }
    )
    client = NavidromeClient("http://navidrome.test:4533", "admin", "secret")

    status = await client.get_scan_status()

    assert status.scanning is scanning


async def test_navidrome_refusing_the_scan_status_raises(http_wire):
    # Wrong credentials: Subsonic answers 200 with status "failed".
    http_wire.respond(
        {"subsonic-response": {"status": "failed", "error": {"code": 40, "message": "Wrong"}}}
    )

    with pytest.raises(NavidromeError):
        await NavidromeClient("http://navidrome.test:4533", "admin", "x").get_scan_status()


@pytest.mark.parametrize("status", [503, 404])
async def test_a_failed_navidrome_call_logs_no_credentials(http_wire, status):
    # httpx puts the whole URL in its error, Subsonic's u/t/s query included; callers log the
    # error with its traceback, which users paste into public issues.
    http_wire.respond(lambda request: httpx.Response(status, request=request))
    client = NavidromeClient("http://navidrome.test:4533", "admin-name", "secret")

    with pytest.raises(NavidromeError) as caught:
        await client.start_scan()

    logged = "".join(traceback.format_exception(caught.value))
    sent = _query(http_wire.request)
    assert "navidrome.test:4533/rest/startScan" in logged
    for secret in ("admin-name", sent["t"][0], sent["s"][0]):
        assert secret not in logged


# --- Describing a failed call for the log -------------------------------------------------------

_CALL = httpx.Request("GET", "http://slskd:5030/api/v0/searches/7/responses?key=secret")
_PATH = "slskd/api/v0/searches/7/responses"


@pytest.mark.parametrize(
    ("error", "described"),
    [
        (httpx.ReadTimeout("", request=_CALL), f"ReadTimeout from {_PATH}"),
        (httpx.ConnectError("refused", request=_CALL), f"ConnectError from {_PATH}: refused"),
        (
            httpx.HTTPStatusError("", request=_CALL, response=httpx.Response(503, request=_CALL)),
            f"HTTPStatusError 503 from {_PATH}",
        ),
        (httpx.ReadTimeout(""), "ReadTimeout"),  # no request to name
        (ValueError("not JSON"), "ValueError: not JSON"),
    ],
)
def test_a_failed_call_is_described_with_its_host_and_path_but_no_query(error, described):
    assert http.describe_error(error) == described
