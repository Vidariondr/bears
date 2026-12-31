"""Discovery smoke checks: the fake ListenBrainz's Playlists (`fake_listenbrainz.py`) as rows of
cards on the home, a Playlist's own page, and the home without a username. None of them change
the Library or the import folder."""

import json
import re

from playwright.sync_api import Browser, expect

from bears.tests.smoke import fake_deezer, fake_listenbrainz
from bears.tests.smoke.harness import SmokeRun

SERIES_NAMES = {
    "weekly-exploration": "Weekly Exploration",
    "weekly-jams": "Weekly Jams",
    "daily-jams": "Daily Jams",
}


def check_rows(run: SmokeRun, browser: Browser) -> None:
    with run.group("discovery rows"):
        pg = run.new_page(browser, 1440, 900, "light")
        pg.goto(f"{run.base_url}/discovery")

        run.step("one row per series, each with its Playlists, newest first")
        for series, name in SERIES_NAMES.items():
            row = pg.get_by_role("region", name=name)
            expect(row).to_be_visible()
            shown = [p for p in fake_listenbrainz.SHOWN if p.series == series]
            cards = row.get_by_role("link")
            expect(cards).to_have_count(len(shown))
            for card, playlist in zip(cards.all(), shown, strict=True):
                count = len(playlist.tracks)
                expect(card).to_contain_text(f"{count} {'track' if count == 1 else 'tracks'}")
                expect(card).to_contain_text("New")
        run.check(
            pg.locator("main a[href^='/discovery/playlists/']").count()
            == len(fake_listenbrainz.SHOWN),
            "the LB Radio playlist isn't shown",
            pg,
        )

        run.step("a card with four covers shows them, one with fewer the bear mark")
        exploration = pg.get_by_role("region", name="Weekly Exploration").get_by_role("link")
        mosaic = exploration.first.locator("img")
        expect(mosaic).to_have_count(4)
        for image in mosaic.all():
            image.scroll_into_view_if_needed()
            expect(image).to_have_js_property("complete", True)
            run.check(image.evaluate("img => img.naturalWidth") > 0, "the cover image loaded", pg)
        expect(exploration.nth(1).locator("img")).to_have_count(0)
        expect(exploration.nth(1).locator("svg")).to_have_count(1)

        run.step("Refresh checks again and stores nothing twice")
        pg.get_by_role("button", name="Refresh").click()
        expect(pg.get_by_role("button", name="Refresh")).to_be_enabled()
        expect(pg.locator("main a[href^='/discovery/playlists/']")).to_have_count(
            len(fake_listenbrainz.SHOWN)
        )
        pg.context.close()


def _row_names(pg) -> list[str]:
    return pg.locator("main section[aria-labelledby] h2").all_inner_texts()


def check_edit_rows(run: SmokeRun, browser: Browser) -> None:
    """Leaves the rows as it found them (default order, none hidden)."""
    with run.group("discovery edit rows"):
        pg = run.new_page(browser, 390, 844, "dark")
        pg.goto(f"{run.base_url}/discovery")
        expect(pg.get_by_role("region", name="Daily Jams")).to_be_visible()

        row_names = pg.locator("main section[aria-labelledby] h2")
        pg.get_by_role("button", name="Edit rows").click()
        panel = pg.get_by_role("group", name="Edit rows")
        said = panel.get_by_role("status")
        expect(panel.get_by_role("button", name=re.compile(r"^Move "))).to_have_count(0)

        run.step("dragging Weekly Jams' grip above the first row saves it first")
        grip = panel.get_by_role("button", name="Reorder Weekly Jams").bounding_box()
        top = panel.get_by_role("listitem").first.bounding_box()
        assert grip is not None and top is not None
        x, y = grip["x"] + grip["width"] / 2, grip["y"] + grip["height"] / 2
        pg.mouse.move(x, y)
        pg.mouse.down()
        pg.mouse.move(x, top["y"] - 10, steps=8)
        pg.mouse.up()
        expect(said).to_have_text("Weekly Jams moved to position 1 of 3")
        expect(row_names).to_have_text(["Weekly Jams", "Weekly Exploration", "Daily Jams"])

        run.step("a focused grip: Space, ↑, Space moves Daily Jams up one and saves it")
        panel.get_by_role("button", name="Reorder Daily Jams").focus()
        pg.keyboard.press("Space")
        pg.keyboard.press("ArrowUp")
        pg.keyboard.press("Space")
        expect(said).to_have_text("Daily Jams moved to position 2 of 3")
        expect(row_names).to_have_text(["Weekly Jams", "Daily Jams", "Weekly Exploration"])

        run.step("Esc puts a picked-up row back")
        pg.keyboard.press("Enter")
        pg.keyboard.press("ArrowUp")
        pg.keyboard.press("Escape")
        expect(said).to_have_text("Daily Jams put back at position 2 of 3")
        expect(panel.get_by_role("listitem")).to_have_text(
            [re.compile(name) for name in ("Weekly Jams", "Daily Jams", "Weekly Exploration")]
        )

        run.step("after Done the home keeps the order; then hide Weekly Jams")
        panel.get_by_role("button", name="Done").click()
        expect(panel).to_have_count(0)
        expect(row_names).to_have_text(["Weekly Jams", "Daily Jams", "Weekly Exploration"])
        pg.get_by_role("button", name="Edit rows").click()
        panel.get_by_role("button", name="Hide Weekly Jams").click()
        expect(pg.get_by_role("region", name="Weekly Jams")).to_have_count(0)
        panel.get_by_role("button", name="Done").click()
        expect(panel).to_have_count(0)

        run.step("after a reload, both stick")
        pg.reload()
        expect(pg.get_by_role("region", name="Daily Jams")).to_be_visible()
        run.check(
            _row_names(pg) == ["Daily Jams", "Weekly Exploration"],
            "Daily Jams first, Weekly Jams hidden",
            pg,
        )

        run.step("showing Weekly Jams again brings back its Playlists")
        pg.get_by_role("button", name="Edit rows").click()
        pg.get_by_role("button", name="Show Weekly Jams").click()
        weekly_jams = [p for p in fake_listenbrainz.SHOWN if p.series == "weekly-jams"]
        expect(pg.get_by_role("region", name="Weekly Jams").get_by_role("link")).to_have_count(
            len(weekly_jams)
        )
        # Showing it started a check: let it end before putting the order back.
        expect(pg.get_by_role("button", name="Refresh")).to_be_enabled()
        pg.request.put(
            f"{run.base_url}/api/discovery/rows",
            data={"order": list(SERIES_NAMES), "hidden": []},
        )
        pg.reload()
        expect(pg.get_by_role("region", name="Daily Jams")).to_be_visible()
        run.check(_row_names(pg) == list(SERIES_NAMES.values()), "the default order is back", pg)
        pg.context.close()


def check_playlist_page(run: SmokeRun, browser: Browser) -> None:
    """Opens Playlists, so it runs after `check_rows` (which expects every card "New")."""
    with run.group("discovery playlist page"):
        pg = run.new_page(browser, 1440, 900, "light")
        pg.goto(f"{run.base_url}/discovery")
        playlist = fake_listenbrainz.SHOWN[0]
        in_library = fake_listenbrainz.EXPLORATION_TRACKS[0]
        counts = f"{len(playlist.tracks)} tracks · 1 in Library"

        run.step("the card counts the track the Library has")
        card = pg.get_by_role("region", name="Weekly Exploration").get_by_role("link").first
        expect(card).to_contain_text(counts)

        run.step("opening it shows its header and tracks, the Library's one marked")
        card.click()
        expect(pg).to_have_url(re.compile(r"/discovery/playlists/\d+$"))
        expect(pg.locator("main h1")).to_contain_text("Weekly Exploration, week of")
        expect(pg.locator("main header")).to_contain_text(counts)
        rows = pg.locator("main tbody tr")
        expect(rows).to_have_count(len(playlist.tracks))
        for row, track in zip(rows.all(), playlist.tracks, strict=True):
            expect(row).to_contain_text(track.title)
            expect(row).to_contain_text(track.artist)
            if track == in_library:
                expect(row).to_contain_text("In Library")
            else:
                expect(row).not_to_contain_text("In Library")
        cover = rows.first.locator("img")
        expect(cover).to_have_js_property("complete", True)
        run.check(
            cover.evaluate("img => img.naturalWidth") > 0, "the track's cover thumbnail loaded", pg
        )

        run.step("reload keeps the page; Back goes home with the New mark gone")
        pg.reload()
        expect(rows).to_have_count(len(playlist.tracks))
        pg.get_by_role("link", name="← Discovery").click()
        expect(card).to_contain_text(counts)
        expect(card).not_to_contain_text("New")
        pg.context.close()

        run.step("a track without a cover shows the placeholder, and a phone fits the page")
        pg = run.new_page(browser, 390, 844, "dark")
        pg.goto(f"{run.base_url}/discovery")
        pg.get_by_role("region", name="Weekly Exploration").get_by_role("link").nth(1).click()
        coverless = pg.locator("main tbody tr").first
        expect(coverless).to_contain_text(fake_listenbrainz.SHOWN[1].tracks[0].title)
        expect(coverless.get_by_role("img", name="No cover art")).to_be_visible()
        run.check(
            pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth"),
            "the Playlist page doesn't scroll sideways on a phone",
            pg,
        )
        pg.context.close()


def check_delete(run: SmokeRun, browser: Browser) -> None:
    """Deletes only `fake_listenbrainz.DELETABLE` (and any other opened Daily Jams), so it runs
    last of the Discovery checks."""
    with run.group("discovery delete"):
        pg = run.new_page(browser, 1440, 900, "light")
        home = pg.request.get(f"{run.base_url}/api/discovery/rows").json()
        ids = {p["mbid"]: p["id"] for row in home["rows"] for p in row["playlists"]}
        from_page, from_card, opened = (ids[p.mbid] for p in fake_listenbrainz.DELETABLE)
        row = pg.get_by_role("region", name="Daily Jams")
        dialog = pg.get_by_role("dialog")

        def card(playlist_id: int):
            return pg.locator(f"main a[href='/discovery/playlists/{playlist_id}']")

        def delete_button(playlist_id: int):
            """A card's ✕ (shown while the card is hovered)."""
            link = pg.locator(f"a[href='/discovery/playlists/{playlist_id}']")
            return pg.locator("main li").filter(has=link).get_by_role("button")

        run.step("Delete playlist on its page asks first, then goes home without it")
        pg.goto(f"{run.base_url}/discovery/playlists/{from_page}")
        pg.get_by_role("button", name="Delete playlist").click()
        expect(dialog).to_contain_text(
            re.compile(r"^Delete Daily Jams, .+\? This can't be undone\.")
        )
        dialog.get_by_role("button", name="Delete").click()
        expect(pg).to_have_url(re.compile(r"/discovery$"))
        expect(card(from_card)).to_be_visible()
        expect(card(from_page)).to_have_count(0)

        run.step("a card's ✕ asks first; Cancel keeps it, Delete removes it")
        card(from_card).hover()
        delete_button(from_card).click()
        expect(dialog).to_contain_text("This can't be undone.")
        dialog.get_by_role("button", name="Cancel").click()
        expect(dialog).to_be_hidden()
        expect(card(from_card)).to_be_visible()
        card(from_card).hover()
        delete_button(from_card).click()
        dialog.get_by_role("button", name="Delete").click()
        expect(dialog).to_be_hidden()
        expect(card(from_card)).to_have_count(0)

        run.step("Delete opened deletes the row's opened Playlists and keeps the New ones")
        # The page shows before its "opened" mark is stored (#38): back on Discovery too soon,
        # the card would still be New.
        with pg.expect_response(
            lambda r: r.request.method == "POST" and r.url.endswith(f"/playlists/{opened}/opened")
        ):
            card(opened).click()
        expect(pg.get_by_role("button", name="Delete playlist")).to_be_visible()
        pg.get_by_role("link", name="← Discovery").click()
        expect(card(opened)).not_to_contain_text("New")
        new_ones = row.get_by_role("link").filter(has_text="New").count()
        opened_count = row.get_by_role("link").count() - new_ones
        plural = "playlist" if opened_count == 1 else "playlists"
        row.get_by_role("button", name=f"Delete opened ({opened_count})").click()
        expect(dialog).to_contain_text(f"Delete {opened_count} opened Daily Jams {plural}?")
        dialog.get_by_role("button", name="Delete").click()
        expect(dialog).to_be_hidden()
        expect(card(opened)).to_have_count(0)
        expect(row.get_by_role("link")).to_have_count(new_ones)
        expect(row.get_by_role("button", name=re.compile("^Delete opened"))).to_have_count(0)

        run.step("after a reload and a Refresh that still sees them, they stay gone")
        pg.reload()
        pg.get_by_role("button", name="Refresh").click()
        expect(pg.get_by_role("button", name="Refresh")).to_be_enabled()
        pg.reload()
        expect(row.get_by_role("link")).to_have_count(new_ones)
        for playlist_id in (from_page, from_card, opened):
            expect(card(playlist_id)).to_have_count(0)
        pg.context.close()


def check_preview(run: SmokeRun, browser: Browser) -> None:
    """Plays from the first Weekly Exploration: its In Library track from the Library, another
    from the fake Deezer (`fake_listenbrainz.deezer_search_track`), and one Deezer lacks."""
    with run.group("discovery preview"):
        pg = run.new_page(browser, 1440, 900, "light")
        pg.goto(f"{run.base_url}/discovery")
        pg.get_by_role("region", name="Weekly Exploration").get_by_role("link").first.click()
        in_library, from_deezer = fake_listenbrainz.EXPLORATION_TRACKS[:2]
        missing = fake_listenbrainz.NO_PREVIEW
        player = pg.get_by_role("region", name="Preview player")
        playing = (
            "(src) => { const a = [...document.querySelectorAll('audio')];"
            " return a.length === 1 && a[0].src.includes(src) && a[0].currentTime > 0 }"
        )

        def one_player(what: str) -> None:
            run.check(
                pg.evaluate("document.querySelectorAll('audio').length") == 1,
                f"one audio player while {what} plays",
                pg,
            )

        run.step("an In Library track plays its Library file")
        pg.get_by_role("button", name=f"Play {in_library.title}").click()
        expect(player).to_contain_text(in_library.title)
        pg.wait_for_function(playing, arg="/api/discovery/tracks/")
        one_player("the Library file")

        run.step("another track plays Deezer's 30-second clip in the same player")
        pg.get_by_role("button", name=f"Play {from_deezer.title}").click()
        expect(player).to_contain_text(from_deezer.title)
        expect(player).to_contain_text("30-second preview")
        pg.wait_for_function(playing, arg=fake_listenbrainz.PREVIEWS_PATH)
        one_player("the Deezer clip")

        run.step("a track Deezer has nothing for toasts No preview found and leaves a disabled ▶")
        row = pg.locator("main tbody tr").filter(has_text=missing.title)
        no_preview = f"No preview found for “{missing.title}”"
        toast = pg.get_by_role("status").filter(has_text=no_preview)
        with run.expect_http_errors(404):
            row.get_by_role("button", name=f"Play {missing.title}").click()
            expect(toast).to_be_visible()
        expect(row.get_by_role("button", name=no_preview)).to_be_disabled()
        expect(row.get_by_role("button", name=f"Play {missing.title}")).to_have_count(0)
        expect(player).to_contain_text(from_deezer.title)
        one_player("the Deezer clip")

        run.step("the toast sits clear of the floating player, and × dismisses it")
        toast_box, player_box = toast.bounding_box(), player.bounding_box()
        run.check(
            toast_box is not None
            and player_box is not None
            and (
                toast_box["y"] + toast_box["height"] <= player_box["y"]
                or toast_box["x"] + toast_box["width"] <= player_box["x"]
            ),
            "the toast doesn't cover the floating player",
            pg,
        )
        toast.get_by_role("button", name="Dismiss").click()
        expect(toast).to_have_count(0)
        expect(pg.get_by_role("status").filter(has_text="No preview found")).to_have_count(0)

        player.get_by_role("button", name="Close player").click()
        expect(player).to_be_hidden()
        pg.context.close()


def check_picks(run: SmokeRun, browser: Browser) -> None:
    """Requests downloads of the second Weekly Exploration's tracks (they stay "Requested": the
    smoke server's downloader does nothing) and opens Weekly Jams."""
    with run.group("discovery picks"):
        pg = run.new_page(browser, 1440, 900, "light")
        home = pg.request.get(f"{run.base_url}/api/discovery/rows").json()
        ids = {p["mbid"]: p["id"] for row in home["rows"] for p in row["playlists"]}
        first, second, jams = (ids[p.mbid] for p in fake_listenbrainz.SHOWN[:3])
        rows = pg.locator("main tbody tr")
        bar = pg.get_by_role("region", name="Download picked tracks")
        tick_all = pg.get_by_role("button", name="Tick all not in Library")

        run.step("without a downloader there are no checkboxes, Tick all or Download bar")

        def no_downloader(route):
            page = route.fetch().json()
            route.fulfill(json={**page, "downloads_available": False})

        pg.route(re.compile(r"/api/discovery/playlists/\d+$"), no_downloader)
        pg.goto(f"{run.base_url}/discovery/playlists/{first}")
        expect(rows).to_have_count(len(fake_listenbrainz.SHOWN[0].tracks))
        expect(pg.get_by_role("checkbox")).to_have_count(0)
        expect(tick_all).to_have_count(0)
        expect(bar).to_have_count(0)
        pg.unroute(re.compile(r"/api/discovery/playlists/\d+$"))

        run.step("Tick all ticks every track not in the Library; Clear unticks them")
        pg.reload()
        in_library = fake_listenbrainz.EXPLORATION_TRACKS[0].title
        expect(pg.get_by_role("checkbox", name=f"Pick {in_library}")).to_be_disabled()
        tick_all.click()
        others = len(fake_listenbrainz.EXPLORATION_TRACKS) - 1
        expect(bar).to_contain_text(f"{others} picked")
        expect(bar.get_by_role("button")).to_have_text(f"Download {others} tracks")
        expect(pg.get_by_role("checkbox", name=f"Pick {in_library}")).not_to_be_checked()
        pg.get_by_role("button", name="Clear").click()
        expect(bar).to_have_count(0)

        run.step("tick two, Download: both rows read Requested and can't be ticked again")
        pg.goto(f"{run.base_url}/discovery/playlists/{second}")
        tracks = fake_listenbrainz.SHOWN[1].tracks
        for track in tracks:
            pg.get_by_role("checkbox", name=f"Pick {track.title}").check()
        bar.get_by_role("button", name="Download 2 tracks").click()
        expect(bar).to_have_count(0)
        expect(rows).to_have_count(len(tracks))
        for row in rows.all():
            expect(row).to_contain_text("Requested")
            expect(row.get_by_role("checkbox")).to_be_disabled()
        pg.reload()
        expect(rows.filter(has_text="Requested")).to_have_count(len(tracks))

        run.step("the same track in another Playlist reads Requested too")
        pg.goto(f"{run.base_url}/discovery/playlists/{jams}")
        shared = rows.filter(has_text=fake_listenbrainz.SHARED_TRACK.title)
        expect(shared).to_contain_text("Requested")
        expect(shared.get_by_role("checkbox")).to_be_disabled()
        expect(rows.filter(has_text="Requested")).to_have_count(1)
        pg.context.close()


def check_search(run: SmokeRun, browser: Browser) -> None:
    """Searches the fake Deezer (`fake_deezer.py`): Tracks with one In Library row, a preview of
    each kind in one player, reload, clearing the box, no hits, and Deezer failing. Changes
    nothing."""
    with run.group("discovery search"):
        pg = run.new_page(browser, 1440, 900, "light")
        pg.goto(f"{run.base_url}/discovery")
        box = pg.get_by_role("searchbox", name="Search")
        tracks = pg.get_by_role("region", name="Tracks")
        rows = tracks.locator("tbody tr")
        player = pg.get_by_role("region", name="Preview player")
        in_library = fake_deezer.SEARCH_TRACKS[0][1]
        other = fake_deezer.SEARCH_TRACKS[1][1]
        playing = (
            "(src) => { const a = [...document.querySelectorAll('audio')];"
            " return a.length === 1 && a[0].src.includes(src) && a[0].currentTime > 0 }"
        )

        run.step("Enter searches; the results take the shelves' place")
        expect(box).to_have_attribute("placeholder", "Search artists, albums, tracks")
        box.fill(fake_deezer.SEARCH_TERM)
        box.press("Enter")
        expect(pg).to_have_url(re.compile(rf"/discovery/search\?q={fake_deezer.SEARCH_TERM}$"))
        expect(rows).to_have_count(8)
        expect(pg.get_by_role("region", name="Weekly Exploration")).to_have_count(0)
        expect(rows.filter(has_text="In Library")).to_have_count(1)
        expect(rows.filter(has_text="In Library")).to_contain_text(in_library)

        run.step("Show more shows every track")
        tracks.get_by_role("button", name="Show more").click()
        expect(rows).to_have_count(len(fake_deezer.SEARCH_TRACKS))

        run.step("a track plays Deezer's clip, the In Library one its Library file, one player")
        pg.get_by_role("button", name=f"Play {other}").click()
        expect(player).to_contain_text("30-second preview")
        pg.wait_for_function(playing, arg=fake_listenbrainz.PREVIEWS_PATH)
        pg.get_by_role("button", name=f"Play {in_library}").click()
        expect(player).to_contain_text(in_library)
        pg.wait_for_function(playing, arg="/api/discovery/library/")
        player.get_by_role("button", name="Close player").click()

        run.step("reload shows the same results, the box holding the query")
        pg.reload()
        expect(box).to_have_value(fake_deezer.SEARCH_TERM)
        expect(rows).to_have_count(8)

        run.step("clearing the box brings the shelves back")
        box.fill("")
        expect(pg).to_have_url(re.compile(r"/discovery$"))
        expect(pg.get_by_role("region", name="Weekly Exploration")).to_be_visible()
        expect(tracks).to_have_count(0)

        run.step("no hits at all says so")
        box.fill(fake_deezer.NOTHING_TERM)
        pg.get_by_role("button", name="Search", exact=True).click()
        expect(pg.get_by_text(f"Nothing found for '{fake_deezer.NOTHING_TERM}'.")).to_be_visible()

        run.step("Deezer failing shows Couldn't reach Deezer with Try again")
        with run.expect_http_errors(502):
            box.fill(fake_deezer.FAILING_TERM)
            box.press("Enter")
            alert = pg.get_by_role("alert").filter(has_text="Couldn't reach Deezer")
            expect(alert).to_be_visible()
            alert.get_by_role("button", name="Try again").click()
            expect(alert).to_be_visible()
        pg.context.close()


def check_search_album(run: SmokeRun, browser: Browser) -> None:
    """Opens an album from the results' Albums group (`fake_deezer.SEARCH_ALBUMS`): its In Library
    card, "N of M in Library", a preview, Tick all not in Library and Download, then Back to the
    results. Leaves the album's three "Ramp" tracks Requested (no other check uses them)."""
    with run.group("discovery search album"):
        pg = run.new_page(browser, 1440, 900, "light")
        box = pg.get_by_role("searchbox", name="Search")
        albums = pg.get_by_role("region", name="Albums")
        cards = albums.get_by_role("listitem")
        rows = pg.locator("main tbody tr")
        bar = pg.get_by_role("region", name="Download picked tracks")
        player = pg.get_by_role("region", name="Preview player")
        not_in_library = len(fake_deezer.ALBUM_TRACKS) - 1

        run.step("the results show Albums, the Library's album marked In Library")
        pg.goto(f"{run.base_url}/discovery")
        box.fill(fake_deezer.SEARCH_TERM)
        box.press("Enter")
        expect(cards).to_have_count(6)
        expect(cards.filter(has_text="In Library")).to_have_count(1)
        expect(cards.filter(has_text="In Library")).to_contain_text(fake_deezer.ALBUM_TITLE)
        albums.get_by_role("button", name="Show more").click()
        expect(cards).to_have_count(len(fake_deezer.SEARCH_ALBUMS))

        run.step("a card opens the album page, the box keeping the query")
        cards.first.get_by_role("link", name=re.compile(fake_deezer.ALBUM_TITLE)).click()
        expect(pg).to_have_url(
            re.compile(rf"/discovery/album/{fake_deezer.ALBUM_ID}\?q={fake_deezer.SEARCH_TERM}$")
        )
        expect(box).to_have_value(fake_deezer.SEARCH_TERM)
        expect(pg.get_by_role("heading", name=fake_deezer.ALBUM_TITLE)).to_be_visible()
        expect(pg.get_by_text(f"1 of {len(fake_deezer.ALBUM_TRACKS)} in Library")).to_be_visible()
        expect(rows).to_have_count(len(fake_deezer.ALBUM_TRACKS))
        expect(rows.first).to_contain_text("In Library")

        run.step("a track plays Deezer's clip in the one player")
        pg.get_by_role("button", name=f"Play {fake_deezer.ALBUM_TRACKS[1][1]}").click()
        expect(player).to_contain_text("30-second preview")
        run.check(pg.evaluate("document.querySelectorAll('audio').length") == 1, "one player", pg)
        player.get_by_role("button", name="Close player").click()

        run.step("Tick all not in Library, then Download: those rows read Requested")
        pg.get_by_role("button", name="Tick all not in Library").click()
        expect(bar).to_contain_text(f"{not_in_library} picked")
        bar.get_by_role("button", name=f"Download {not_in_library} tracks").click()
        expect(bar).to_have_count(0)
        expect(rows.filter(has_text="Requested")).to_have_count(not_in_library)

        run.step("Back returns to the results")
        pg.get_by_role("button", name="← Back").click()
        expect(pg).to_have_url(re.compile(rf"/discovery/search\?q={fake_deezer.SEARCH_TERM}$"))
        expect(albums).to_be_visible()
        expect(pg.get_by_role("region", name="Tracks").locator("tbody tr")).to_have_count(8)
        pg.context.close()


def check_search_artist(run: SmokeRun, browser: Browser) -> None:
    """Opens an artist from the results' Artists group (`fake_deezer.SEARCH_ARTISTS`): its In
    Library picture, Top songs and the discography's three groups (the compilation left out), an
    album from a card, the album's artist link, Back step by step, and the artist links on a
    track row and under an album card. Changes nothing."""
    with run.group("discovery search artist"):
        pg = run.new_page(browser, 1440, 900, "light")
        box = pg.get_by_role("searchbox", name="Search")
        artists = pg.get_by_role("region", name="Artists")
        cards = artists.get_by_role("listitem")
        top = pg.get_by_role("region", name="Top songs").locator("tbody tr")
        artist_url = re.compile(
            rf"/discovery/artist/{fake_deezer.ARTIST_ID}\?q={fake_deezer.SEARCH_TERM}$"
        )
        results_url = re.compile(rf"/discovery/search\?q={fake_deezer.SEARCH_TERM}$")
        artist_heading = pg.get_by_role("heading", name=fake_deezer.ARTIST_NAME)
        back = pg.get_by_role("button", name="← Back")

        run.step("the results show Artists first, the Library's album artist In Library")
        pg.goto(f"{run.base_url}/discovery")
        box.fill(fake_deezer.SEARCH_TERM)
        box.press("Enter")
        expect(cards).to_have_count(6)
        expect(cards.filter(has_text="In Library")).to_have_count(1)
        expect(cards.filter(has_text="In Library")).to_contain_text(fake_deezer.ARTIST_NAME)
        artists.get_by_role("button", name="Show more").click()
        expect(cards).to_have_count(len(fake_deezer.SEARCH_ARTISTS))

        run.step("a picture opens the artist page: Top songs, then Albums, EPs and Singles")
        cards.first.get_by_role("link").click()
        expect(pg).to_have_url(artist_url)
        expect(box).to_have_value(fake_deezer.SEARCH_TERM)
        expect(artist_heading).to_be_visible()
        shown = [r for page in fake_deezer.RELEASES for r in page if r[2] != "compile"]
        expect(pg.get_by_text(f"{len(shown)} releases")).to_be_visible()
        expect(top).to_have_count(len(fake_deezer.TOP_TRACKS))
        expect(top.filter(has_text="In Library")).to_have_count(1)
        for group, count in (("Albums", 2), ("EPs", 1), ("Singles", 1)):
            expect(pg.get_by_role("region", name=group).get_by_role("listitem")).to_have_count(
                count
            )
        expect(pg.get_by_text("Best of the Oscillators")).to_have_count(0)

        run.step("a card opens the album page, whose artist links back to the artist")
        albums = pg.get_by_role("region", name="Albums")
        albums.get_by_role("link", name=re.compile(fake_deezer.ALBUM_TITLE)).first.click()
        expect(pg).to_have_url(re.compile(rf"/discovery/album/{fake_deezer.ALBUM_ID}\?q="))
        expect(pg.get_by_role("heading", name=fake_deezer.ALBUM_TITLE)).to_be_visible()
        pg.locator("main header").get_by_role("link", name=fake_deezer.ARTIST_NAME).click()
        expect(pg).to_have_url(artist_url)
        expect(artist_heading).to_be_visible()

        run.step("Back steps back: album, artist, results")
        back.click()
        expect(pg).to_have_url(re.compile(rf"/discovery/album/{fake_deezer.ALBUM_ID}\?q="))
        back.click()
        expect(pg).to_have_url(artist_url)
        back.click()
        expect(pg).to_have_url(results_url)

        run.step("a track row's artist name opens the artist page")
        row = pg.get_by_role("region", name="Tracks").locator("tbody tr").first
        row.get_by_role("link", name=fake_deezer.ARTIST_NAME).click()
        expect(pg).to_have_url(artist_url)
        expect(top).to_have_count(len(fake_deezer.TOP_TRACKS))

        run.step("the artist name under an album card opens the artist page")
        back.click()
        expect(pg).to_have_url(results_url)
        album_card = pg.get_by_role("region", name="Albums").get_by_role("listitem").first
        album_card.get_by_role("link", name=fake_deezer.ARTIST_NAME).click()
        expect(pg).to_have_url(artist_url)
        expect(top).to_have_count(len(fake_deezer.TOP_TRACKS))
        pg.context.close()


def check_search_without_username(run: SmokeRun, browser: Browser) -> None:
    with run.group("discovery search without a username"):
        pg = run.new_page(browser, 390, 844, "dark")
        home = pg.request.get(f"{run.base_url}/api/discovery/rows").json()
        empty = {**home, "username": "", "rows": [{**r, "playlists": []} for r in home["rows"]]}
        pg.route(
            "**/api/discovery/rows",
            lambda r: r.fulfill(content_type="application/json", body=json.dumps(empty)),
        )
        pg.goto(f"{run.base_url}/discovery")

        run.step("the box shows, and a search replaces the username's empty state")
        box = pg.get_by_role("searchbox", name="Search")
        box.fill(fake_deezer.SEARCH_TERM)
        box.press("Enter")
        expect(pg.get_by_role("region", name="Tracks")).to_be_visible()
        expect(
            pg.get_by_text("Add your ListenBrainz username to see your playlists")
        ).to_be_hidden()
        pg.context.close()


def check_empty_state(run: SmokeRun, browser: Browser) -> None:
    with run.group("discovery without a username"):
        pg = run.new_page(browser, 390, 844, "dark")
        home = pg.request.get(f"{run.base_url}/api/discovery/rows").json()
        empty = {**home, "username": "", "rows": [{**r, "playlists": []} for r in home["rows"]]}
        pg.route(
            "**/api/discovery/rows",
            lambda r: r.fulfill(content_type="application/json", body=json.dumps(empty)),
        )
        pg.goto(f"{run.base_url}/discovery")

        run.step("asks for the username and links to Settings")
        expect(
            pg.get_by_text("Add your ListenBrainz username to see your playlists")
        ).to_be_visible()
        expect(pg.get_by_text("Turn on ListenBrainz scrobbling in Navidrome")).to_be_visible()
        pg.get_by_role("link", name="Open Settings").click()
        expect(pg.locator("#listenbrainz-username")).to_be_visible()
        pg.context.close()


def check_search_picks(run: SmokeRun, browser: Browser) -> None:
    """Picks Search tracks to download (`fake_deezer.PICK_TRACKS`): a tick on one copy of a song
    disables the other, and the request shows on both copies and on the first Weekly
    Exploration's row of the same song. Leaves "Sawtooth" and that Playlist track Requested (the
    smoke server's downloader does nothing); runs after `check_picks`, whose Playlist request
    shows here."""
    with run.group("discovery search picks"):
        pg = run.new_page(browser, 1440, 900, "light")
        rows = pg.get_by_role("region", name="Tracks").locator("tbody tr")
        bar = pg.get_by_role("region", name="Download picked tracks")
        _, _, explored, shared = (t[1] for t in fake_deezer.PICK_TRACKS)
        copies = pg.get_by_role("checkbox", name=f"Pick {fake_deezer.SAWTOOTH}")

        run.step("a request made from a Playlist shows on the same song's Search row")
        pg.goto(f"{run.base_url}/discovery/search?q={fake_deezer.PICK_TERM}")
        expect(rows).to_have_count(len(fake_deezer.PICK_TRACKS))
        expect(rows.filter(has_text=shared)).to_contain_text("Requested")
        expect(pg.get_by_role("checkbox", name=f"Pick {shared}")).to_be_disabled()

        run.step("ticking one copy of a song disables the other")
        expect(copies).to_have_count(2)
        copies.first.check()
        expect(copies.nth(1)).to_be_disabled()
        pg.get_by_role("checkbox", name=f"Pick {explored}").check()
        expect(bar).to_contain_text("2 picked")

        run.step("Download: both copies and the other track read Requested")
        bar.get_by_role("button", name="Download 2 tracks").click()
        expect(bar).to_have_count(0)
        expect(rows.filter(has_text="Requested")).to_have_count(len(fake_deezer.PICK_TRACKS))
        expect(copies.first).to_be_disabled()
        expect(copies.nth(1)).to_be_disabled()
        pg.reload()
        expect(rows.filter(has_text="Requested")).to_have_count(len(fake_deezer.PICK_TRACKS))

        run.step("the request shows on the Playlist row of the same song")
        home = pg.request.get(f"{run.base_url}/api/discovery/rows").json()
        ids = {p["mbid"]: p["id"] for row in home["rows"] for p in row["playlists"]}
        pg.goto(f"{run.base_url}/discovery/playlists/{ids[fake_listenbrainz.SHOWN[0].mbid]}")
        expect(pg.locator("main tbody tr").filter(has_text=explored)).to_contain_text("Requested")
        pg.context.close()
