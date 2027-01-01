"""Importer smoke checks. `check_states` only fakes API responses; `check_flows` accepts and
rejects for real, so it runs last.
"""

import json
import re
import tempfile
from pathlib import Path

from playwright.sync_api import Browser, Locator, Page, Route, expect

from bears.core.covers import read_front_cover
from bears.tests.core.replaygain_helpers import replaygain_tags
from bears.tests.smoke import fake_releases, scenario
from bears.tests.smoke.fake_sources import DISCOGS_PAGE_URL, IDENTIFY_COVER_PNG, solid_png
from bears.tests.smoke.harness import SmokeRun
from bears.tests.smoke.importer_page import ImporterPage

# What each row's status glyph should say once matching settled (see fake_sources.py's rules).
EXPECTED_ROW_STATUS = (
    (scenario.ALREADY_IN_LIBRARY, "awaiting_review"),
    (scenario.EXISTING_ALBUM, "awaiting_review"),
    (scenario.PLAIN_ACCEPT, "awaiting_review"),
    (scenario.REJECT_THEN_EDIT, "awaiting_review"),
    (scenario.LONG_NAMES, "awaiting_review"),
    (scenario.JUNK_FILENAME, "awaiting_review"),
    (scenario.NO_MATCH, "no_match"),
    (scenario.WAV, "awaiting_review"),
    (scenario.LIBRARY_CANDIDATE, "awaiting_review"),
)


def check_states(run: SmokeRun, browser: Browser) -> None:
    """Every Incoming track state, including error with Retry, which no Candidate source can
    cause: it's reached by faking `/api/importer/pending`."""
    with run.group("importer states"):
        for scheme in ("light", "dark"):
            run.step(f"{scheme}: every state")
            pg = run.new_page(browser, 1440, 900, scheme)

            def fake_states(route: Route) -> None:
                response = route.fetch()
                rows = response.json()
                # Single tracks: an Incoming album's member opens the album panel instead.
                single = [r for r in rows if r["incoming_album_id"] is None]
                single[0].update(status="error", error="Could not read the file's tags.")
                single[1].update(status="scanning", matching_step="fingerprinting")
                route.fulfill(response=response, body=json.dumps(rows))

            pg.route("**/api/importer/pending", fake_states)
            pg.goto(f"{run.base_url}/importer")
            importer = ImporterPage(pg)
            expect(importer.rows).to_have_count(len(scenario.INCOMING))
            shown = set(
                pg.locator("[data-status]").evaluate_all("els => els.map(e => e.dataset.status)")
            )
            want = {"error", "matching", "awaiting_review", "no_match"}
            run.check(shown == want, f"row states shown {sorted(shown)}, want {sorted(want)}", pg)

            run.step(f"{scheme}: error state offers Retry")
            importer.rows.filter(has=pg.locator("[data-status=error]")).click()
            retry = importer.action("Retry")
            expect(retry).to_be_visible()
            # The row isn't really in error, so the server refuses; the request is what counts.
            # Waits for the refusal's console line, not just the request: one logged after the
            # block would be an unexpected error (#38).
            with (
                run.expect_http_errors(409),
                pg.expect_console_message(lambda m: "status of 409" in m.text),
                pg.expect_request(lambda r: r.method == "POST" and r.url.endswith("/retry")),
            ):
                retry.click()
            pg.context.close()

            run.step(f"{scheme}: empty importer")
            pg = run.new_page(browser, 1440, 900, scheme)
            pg.route("**/api/importer/pending", lambda r: r.fulfill(json=[]))
            pg.goto(f"{run.base_url}/importer")
            expect(pg.get_by_text("New files in your import folder show up here")).to_be_visible()
            pg.context.close()


def check_incoming_album(run: SmokeRun, browser: Browser) -> None:
    """The files dropped in as one folder show as one Incoming album box with its members; the
    files directly in the import folder are Single tracks. A member opens the album panel with
    itself shown inline. Read-only: `check_accept_album` acts on the album, last."""
    with run.group("importer incoming album"):
        pg = run.new_page(browser, 1440, 900)
        pg.goto(f"{run.base_url}/importer")
        importer = ImporterPage(pg)
        expect(importer.rows).to_have_count(len(scenario.INCOMING))

        run.step("one Incoming album box, then Single tracks")
        expect(importer.album_boxes).to_have_count(1)
        box = importer.album_boxes.first
        expect(box).to_have_attribute("data-incoming-album", scenario.INCOMING_ALBUM_FOLDER)
        expect(box).to_contain_text(f"{scenario.INCOMING_ALBUM_FOLDER}/ · 3 files")
        expect(box.locator("li button")).to_have_count(len(scenario.INCOMING_ALBUM))
        for track in scenario.INCOMING_ALBUM:
            expect(box.locator("li button").filter(has_text=track.title)).to_have_count(1)
        singles = len(scenario.INCOMING) - len(scenario.INCOMING_ALBUM)
        expect(importer.single_tracks.locator("li button")).to_have_count(singles)
        expect(importer.single_tracks).to_contain_text("Single tracks")

        run.step("a member opens the album panel with that file inline")
        member = scenario.INCOMING_ALBUM[1]
        importer.row(member.title).click()
        expect(importer.band.locator("h2")).to_have_text(member.tags.album)
        expect(importer.member_detail).to_have_count(1)
        expect(importer.member_detail).to_contain_text(member.filename)
        expect(importer.member_detail).to_contain_text("In the file")
        expect(importer.action("Accept album")).to_be_enabled()

        run.step("the heading opens the album panel, its Release found by the album search")
        importer.album_heading(box).click()
        expect(importer.band.locator("h2")).to_have_text(scenario.INCOMING_ALBUM[0].tags.album)
        expect(importer.member_detail).to_have_count(0)
        expect(importer.band).to_contain_text(f"3 files from {scenario.INCOMING_ALBUM_FOLDER}/")
        chosen = importer.album_candidates.and_(pg.locator("[aria-pressed=true]"))
        expect(chosen).to_have_attribute(
            "data-album-candidate", f"musicbrainz:{fake_releases.INCOMING_ALBUM_MBID}"
        )
        expect(chosen).to_contain_text("3 of 3 files")

        run.step("the band shows the dropped folder's cover, which every file will get")
        size = scenario.INCOMING_ALBUM_COVER_SIZE
        expect(importer.band.locator("[data-cover-caption]")).to_have_text(
            f"{size}×{size} · will embed"
        )
        expect(importer.band.locator("[data-cover-caption]")).to_have_attribute(
            "title", "In the dropped folder"
        )
        expect(importer.band.get_by_role("button", name="Change cover")).to_be_visible()

        run.step("each file under its track, the fourth track Missing")
        expect(importer.album_tracks).to_contain_text("Tracks · 3 of 4 with a file")
        for number, track in enumerate(scenario.INCOMING_ALBUM, start=1):
            row = importer.album_track(number)
            expect(row).to_contain_text(track.tags.title)
            expect(row.locator("[data-album-file]")).to_have_text(
                f"↳ {Path(track.filename).name}0:{scenario.SECONDS:02d}"
            )
        missing = importer.album_track(4)
        expect(missing).to_have_attribute("data-missing", "true")
        expect(missing).to_contain_text(fake_releases.INCOMING_ALBUM_MISSING)
        expect(pg.get_by_role("group", name="Not on this Release")).to_have_count(0)
        pg.context.close()


def check_album_tag_edits(run: SmokeRun, browser: Browser) -> None:
    """Edit tags over the chosen Release (outlined, counted in the band, shown in a file's
    Will be) and Tag by hand's form. Puts the album back as it was: the edits undone and the
    Release chosen again, for `check_accept_album`."""
    with run.group("importer album tag edits"):
        pg = run.new_page(browser, 1440, 900)
        pg.goto(f"{run.base_url}/importer")
        importer = ImporterPage(pg)
        importer.album_heading(importer.album_boxes.first).click()
        first = scenario.INCOMING_ALBUM[0]
        expect(importer.album_tracks).to_contain_text("Tracks · 3 of 4 with a file")

        run.step("Edit tags: a track's title edited, outlined and counted")
        importer.album_tracks.get_by_role("button", name="Edit tags").click()
        title = importer.album_track(1).get_by_label("Title", exact=True)
        expect(title).to_have_value(first.tags.title)
        title.fill(f"{first.tags.title} (Edit)")
        expect(title).to_have_attribute("data-edited", "true")
        expect(importer.band).to_contain_text("1 tag edited")

        run.step("the file's Will be shows the edit")
        importer.album_file(Path(first.filename).name).click()
        expect(importer.member_detail).to_contain_text(f"{first.tags.title} (Edit)")

        run.step("Undo my changes, then Done")
        importer.album_tracks.get_by_role("button", name="Undo my changes").click()
        expect(title).to_have_value(first.tags.title)
        expect(importer.band).not_to_contain_text("tag edited")
        importer.album_tracks.get_by_role("button", name="Done").click()
        expect(importer.album_track(1)).to_contain_text(first.tags.title)
        expect(importer.member_detail).not_to_contain_text("(Edit)")

        run.step("Tag by hand: a row per file, numbered in their order")
        pg.locator("[data-tag-by-hand]").click()
        form = pg.locator("[data-tag-by-hand-form]")
        expect(form.locator("[data-hand-row]")).to_have_count(len(scenario.INCOMING_ALBUM))
        for number, track in enumerate(scenario.INCOMING_ALBUM, start=1):
            row = form.locator(f"[data-hand-row='{Path(track.filename).name}']")
            expect(row.get_by_label("Title", exact=True)).to_have_value(track.tags.title)
            expect(row.get_by_label("Track", exact=True)).to_have_value(str(number))
        expect(importer.action("Accept album")).to_be_enabled()

        run.step("choosing the Release again leaves Tag by hand")
        importer.album_candidates.first.click()
        expect(form).to_have_count(0)
        expect(importer.album_tracks).to_contain_text("Tracks · 3 of 4 with a file")
        pg.context.close()


def check_group_by_hand(run: SmokeRun, browser: Browser) -> None:
    """Two single tracks ticked and Review as an album make an Incoming album grouped by hand,
    opened; Break up puts them back as single tracks, so the fakes end as they started."""
    with run.group("importer group by hand"):
        pg = run.new_page(browser, 1440, 900)
        pg.goto(f"{run.base_url}/importer")
        importer = ImporterPage(pg)
        expect(importer.rows).to_have_count(len(scenario.INCOMING))
        picked = (scenario.PLAIN_ACCEPT, scenario.REJECT_THEN_EDIT)

        run.step("one tick shows no bar; two show 'N picked · Review as an album'")
        importer.pick(picked[0].title).check()
        expect(importer.picked_bar).to_have_count(0)
        importer.pick(picked[1].title).check()
        expect(importer.picked_bar).to_contain_text("2 picked")

        run.step("Review as an album makes its own box, grouped by hand, and opens it")
        importer.picked_bar.get_by_role("button", name="Review as an album").click()
        expect(importer.hand_grouped).to_have_count(1)
        box = importer.hand_grouped
        expect(box).to_contain_text("grouped by hand · 2 files")
        for track in picked:
            expect(box.locator("li button").filter(has_text=track.title)).to_have_count(1)
            single = importer.single_tracks.locator("li").filter(has_text=track.title)
            expect(single).to_have_count(0)
        expect(importer.album_heading(box)).to_have_attribute("aria-current", "true")
        expect(importer.action("Break up")).to_be_visible()
        expect(importer.picked_bar).to_have_count(0)

        run.step("Break up puts them back under Single tracks")
        importer.action("Break up").click()
        expect(importer.hand_grouped).to_have_count(0)
        singles = len(scenario.INCOMING) - len(scenario.INCOMING_ALBUM)
        expect(importer.single_tracks.locator("li button")).to_have_count(singles)
        pg.context.close()


UPLOADED = scenario.Track("Uploaded Tone.mp3", 520)


def check_upload(run: SmokeRun, browser: Browser) -> None:
    """Upload files: an MP3 goes up and shows in the Incoming list; a text file beside it is
    skipped and listed. Runs last: it adds an Incoming track the other checks don't count."""
    with run.group("importer upload"), tempfile.TemporaryDirectory() as tmp:
        song = Path(tmp) / UPLOADED.filename
        scenario.make_track(UPLOADED, song)
        notes = Path(tmp) / "notes.txt"
        notes.write_text("not audio")
        pg = run.new_page(browser, 1440, 900)
        pg.goto(f"{run.base_url}/importer")
        importer = ImporterPage(pg)
        expect(importer.rows.first).to_be_visible()

        run.step("Upload files sends the audio and skips the rest")
        with pg.expect_file_chooser() as chooser:
            pg.get_by_role("button", name="Upload files").click()
        with pg.expect_response(lambda r: "/api/importer/uploads/" in r.url) as response:
            chooser.value.set_files([str(song), str(notes)])
        run.check(response.value.status == 201, f"upload answered {response.value.status}", pg)
        expect(pg.get_by_text("Skipped 1 file that isn't audio: notes.txt")).to_be_visible()

        run.step("the uploaded file shows in the Incoming list")
        expect(importer.row(UPLOADED.title)).to_have_count(1, timeout=20_000)

        run.step("Upload folder is offered under Upload files")
        pg.get_by_role("button", name="More ways to upload").click()
        expect(pg.get_by_role("menuitem", name="Upload folder")).to_be_visible()
        pg.keyboard.press("Escape")
        expect(pg.get_by_role("menuitem", name="Upload folder")).to_have_count(0)
        pg.context.close()


def check_accept_album(run: SmokeRun, browser: Browser) -> None:
    """Place a file by hand, Accept album, and find it in Recently handled. Runs last of the
    importer checks: it takes the Incoming album out of the import folder."""
    with run.group("importer accept album"):
        pg = run.new_page(browser, 1440, 900)
        pg.goto(f"{run.base_url}/importer")
        importer = ImporterPage(pg)
        box = importer.album_boxes.first
        importer.album_heading(box).click()
        expect(importer.album_tracks).to_contain_text("Tracks · 3 of 4 with a file")

        run.step("a file placed on another track by hand moves there")
        moved = scenario.INCOMING_ALBUM[2]
        importer.album_file(Path(moved.filename).name).click()
        expect(importer.member_detail).to_have_count(1)
        importer.member_detail.get_by_label("Track").select_option(
            label=f"4. {fake_releases.INCOMING_ALBUM_MISSING}"
        )
        expect(importer.album_track(4).locator("[data-album-file]")).to_contain_text(
            Path(moved.filename).name
        )
        expect(importer.album_track(3)).to_have_attribute("data-missing", "true")
        expect(
            importer.member_detail.get_by_role("cell", name=fake_releases.INCOMING_ALBUM_MISSING)
        ).to_be_visible()

        run.step("Accept album puts every file in; the album leaves the list")
        importer.action("Accept album").click()
        expect(importer.album_boxes).to_have_count(0, timeout=20_000)
        for track in scenario.INCOMING_ALBUM:
            importer.gone(track.title)

        run.step("Recently handled shows the Incoming album as one entry")
        importer.recently_handled.click()
        entry = importer.dialog.locator("[data-handled-album]")
        expect(entry).to_have_count(1)
        expect(entry).to_contain_text(f"Accepted {moved.tags.album}, 3 tracks")
        pg.keyboard.press("Escape")
        pg.context.close()


def check_flows(run: SmokeRun, browser: Browser, library_dir: Path) -> None:
    with run.group("importer flows"):
        pg = run.new_page(browser, 1440, 800)
        pg.goto(f"{run.base_url}/importer")
        importer = ImporterPage(pg)
        expect(importer.rows).to_have_count(len(scenario.INCOMING))

        run.step("row states")
        for track, status in EXPECTED_ROW_STATUS:
            glyph = importer.row(track.title).locator("[data-status]")
            run.check(
                glyph.get_attribute("data-status") == status, f"{track.filename} shows {status}", pg
            )

        run.step("select and switch every Incoming track")
        for track in scenario.INCOMING:
            if track in scenario.INCOMING_ALBUM:
                # A member opens its album panel, with itself inline.
                importer.row(track.title).click()
                expect(importer.member_detail).to_contain_text(track.filename)
            else:
                importer.select(track)
            run.check(
                importer.row(track.title).get_attribute("aria-current") == "true",
                f"{track.filename} is marked selected",
                pg,
            )

        run.step("switch Candidate")
        importer.select(scenario.PLAIN_ACCEPT)
        expect(importer.cover_caption).to_have_text("600×600 · will embed")
        band_cover = importer.band.locator("img").first
        before = band_cover.get_attribute("src")
        importer.candidates.nth(1).click()
        expect(importer.candidates.nth(1)).to_have_attribute("aria-pressed", "true")
        expect(importer.cover_caption).to_have_text("300×300 · will embed")
        after = band_cover.get_attribute("src")
        run.check(before != after, "the band's cover follows the chosen Candidate", pg)
        # The row keeps the file's own title and artist, not the search hit's ("Fake Search").
        expect(importer.selected_row).to_contain_text(scenario.PLAIN_ACCEPT.title)
        expect(importer.selected_row).not_to_contain_text("Fake Search")
        thumbnail = importer.selected_row.locator("img")
        run.check(
            thumbnail.get_attribute("src") == after,
            "the list thumbnail follows the chosen Candidate",
            pg,
        )
        importer.candidates.nth(0).click()

        run.step("Change cover: pick another cover, keep it across Candidates, Use default")
        expect(importer.cover_caption).to_have_text("600×600 · will embed")
        importer.action("Change cover").click()
        expect(importer.change_cover).to_be_visible()
        # The file has no Embedded cover and the album is new: both tiles are there, empty.
        expect(importer.cover_tiles.filter(has_text="Inside the file")).to_contain_text(
            "None in this file"
        )
        expect(importer.cover_tiles.filter(has_text="In the album folder")).to_contain_text(
            "New album"
        )
        expect(importer.cover_tiles.filter(has_text="From fake-identify")).to_contain_text(
            "600×600"
        )
        importer.cover_tiles.filter(has_text="From fake-search").click()
        expect(importer.change_cover).to_be_hidden()
        expect(importer.cover_caption).to_have_text("300×300 · will embed")
        importer.candidates.nth(1).click()
        importer.candidates.nth(0).click()
        expect(importer.cover_caption).to_have_text("300×300 · will embed")
        pg.reload()
        importer.select(scenario.PLAIN_ACCEPT)
        expect(importer.cover_caption).to_have_text("300×300 · will embed")
        # The Incoming list's thumbnail and the modal both show which cover is chosen.
        expect(importer.selected_row.locator("img")).to_have_attribute(
            "src", re.compile("chosen-cover")
        )
        importer.action("Change cover").click()
        expect(importer.cover_tiles.filter(has_text="From fake-search")).to_have_attribute(
            "aria-pressed", "true"
        )
        expect(importer.change_cover.get_by_role("button", name="Use default")).to_have_attribute(
            "aria-pressed", "false"
        )
        importer.change_cover.get_by_role("button", name="Use default").click()
        expect(importer.change_cover).to_be_hidden()
        expect(importer.cover_caption).to_have_text("600×600 · will embed")

        run.step("Change cover: search covers, one source down, pick a result")
        importer.action("Change cover").click()
        search = importer.change_cover.get_by_role("searchbox", name="Cover search")
        expect(search).to_have_value("Sine Collective Test Tones")
        search.fill("Cover Band Test Tones")
        importer.change_cover.get_by_role("button", name="Search covers").click()
        found = importer.cover_tiles.filter(has_text="Cover Band – Cover Band Test Tones")
        expect(found).to_have_count(3)
        expect(found.filter(has_text="From Cover Art Archive")).to_contain_text("400×400")
        # Discogs' terms: its tiles credit it, linked (no nofollow) to the release's page.
        credit = importer.change_cover.get_by_role("link", name="Data provided by Discogs")
        expect(credit).to_have_count(1)
        expect(credit).to_have_attribute("href", DISCOGS_PAGE_URL)
        run.check(
            "nofollow" not in (credit.get_attribute("rel") or ""),
            "the Discogs credit isn't nofollow",
            pg,
        )
        expect(importer.change_cover).to_contain_text("Couldn’t search Fake Down Service")
        found.filter(has_text="From iTunes").click()
        expect(importer.change_cover).to_be_hidden()
        expect(importer.cover_caption).to_have_text("700×700 · will embed")

        run.step("Change cover: an uploaded image becomes the Chosen cover")
        importer.action("Change cover").click()
        importer.change_cover.get_by_label("Cover image file").set_input_files(
            files=[
                {
                    "name": "scan.png",
                    "mimeType": "image/png",
                    "buffer": solid_png((0x55, 0x3D, 0xC8), 200),
                }
            ]
        )
        expect(importer.change_cover).to_be_hidden()
        expect(importer.cover_caption).to_have_text("200×200 · will embed")
        importer.action("Change cover").click()
        importer.change_cover.get_by_role("button", name="Use default").click()
        expect(importer.cover_caption).to_have_text("600×600 · will embed")

        run.step("seek bar width")
        seek_width = pg.get_by_label("Seek").bounding_box()["width"]
        run.check(seek_width <= 321, f"seek bar is at most 20rem wide ({seek_width:.0f}px)", pg)

        run.step("band sticks while scrolling at desktop width")
        pg.set_viewport_size({"width": 1440, "height": 420})
        # 100px into the panel: the band sticks within its panel, and the Incoming list (album
        # boxes included) is taller than this one, so scrolling to the page's end would carry the
        # panel's end, band and all, out of view.
        importer.detail.evaluate(
            "el => window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY + 100)"
        )
        expect(importer.band).to_have_attribute("data-stuck", "true")
        accept = importer.action("Accept").bounding_box()
        run.check(
            abs(importer.band.bounding_box()["y"]) < 1,
            "the band sits at the top of the viewport",
            pg,
        )
        run.check(0 <= accept["y"] < 420, "Accept stays in view", pg)
        pg.set_viewport_size({"width": 1440, "height": 800})
        pg.mouse.wheel(0, -2000)

        run.step("play, then switch track")
        importer.select(scenario.PLAIN_ACCEPT)
        importer.band.get_by_role("button", name="Play").click()
        pg.wait_for_function("document.querySelector('audio').currentTime > 0")
        importer.select(scenario.EXISTING_ALBUM)
        run.check(
            pg.evaluate("[...document.querySelectorAll('audio')].every(a => a.paused)"),
            "switching track stops playback",
            pg,
        )

        run.step("manual search")
        importer.select(scenario.JUNK_FILENAME)
        before_count = importer.candidates.count()
        search = pg.get_by_placeholder("Search iTunes/Deezer/MusicBrainz")
        search.fill("anything at all")
        search.press("Enter")
        expect(importer.candidates).to_have_count(before_count + 2)
        expect(importer.candidates.nth(before_count)).to_have_attribute("aria-pressed", "true")
        expect(importer.selected_row).not_to_contain_text("Searched Song")
        expect(importer.candidates.nth(before_count + 1)).to_contain_text("· Compilation")
        expect(importer.candidates.nth(before_count)).not_to_contain_text("Compilation")
        # Its Separate artists: each one highlighted in the Will be artist credit.
        proposed_artist = importer.tag_value("Artist", "proposed")
        expect(proposed_artist).to_contain_text("feat.")
        expect(proposed_artist.locator("[data-credit-artist]")).to_have_count(2)
        importer.candidates.nth(0).click()
        expect(importer.row(scenario.JUNK_FILENAME.title)).to_have_count(1)

        run.step("a cover that fails to load shows the placeholder")
        search.fill("no art")
        search.press("Enter")
        coverless = importer.candidates.filter(has_text="Coverless Song")
        coverless.click()
        # Buttons hide their children from the accessibility tree, so find the placeholder by label.
        placeholder = '[aria-label="No cover art"]'
        for name, where in (
            ("the Coverless Song Candidate", coverless),
            ("the band", importer.band),
            ("the selected row", importer.selected_row),
        ):
            try:
                expect(where.locator(placeholder)).to_be_visible()
            except AssertionError:
                raise AssertionError(
                    f"{name} has no cover placeholder: {_cover_shown(where)}"
                ) from None
        importer.candidates.nth(0).click()

        run.step("Change cover: a bad image fails in the modal, not at Accept")
        importer.action("Change cover").click()
        with run.expect_http_errors(422):
            importer.cover_tiles.filter(has_text="Bare Album").click()
            expect(importer.change_cover.get_by_role("alert")).to_contain_text("JPEG or PNG")
        expect(importer.change_cover).to_be_visible()
        with run.expect_http_errors(422):
            importer.change_cover.get_by_label("Cover image file").set_input_files(
                files=[{"name": "cover.gif", "mimeType": "image/gif", "buffer": b"GIF89a"}]
            )
            # Unlike the Bare Album message above ("The cover isn't ..."), so this waits for it.
            expect(importer.change_cover.get_by_role("alert")).to_contain_text(
                "That cover isn't a JPEG or PNG"
            )
        with run.expect_http_errors(422):
            importer.change_cover.get_by_label("Image link").fill("https://covers.invalid/x.jpg")
            importer.change_cover.get_by_role("button", name="Use link").click()
            expect(importer.change_cover.get_by_role("alert")).to_contain_text("Couldn't download")
        expect(importer.change_cover).to_be_visible()
        pg.keyboard.press("Escape")
        expect(importer.change_cover).to_be_hidden()

        run.step("no match found")
        importer.select(scenario.NO_MATCH)
        expect(importer.detail.get_by_text("No match found", exact=True)).to_be_visible()
        run.check(
            importer.action("Accept").count() == 1 and importer.action("Edit tags").count() == 1,
            "no match still offers Accept and Edit tags",
            pg,
        )

        run.step("WAV hides Accept")
        importer.select(scenario.WAV)
        expect(importer.action("Reject")).to_be_visible()
        run.check(importer.action("Accept").count() == 0, "a WAV has no Accept", pg)
        run.check(importer.action("Edit tags").count() == 0, "a WAV has no Edit tags", pg)

        run.step("Edit tags, then Cancel")
        importer.select(scenario.PLAIN_ACCEPT)
        # The band says what the file is: artist · format · length.
        expect(importer.band.locator("[data-file-facts]")).to_have_text(
            re.compile(r"^Sine Collective · MP3 · \d+:\d\d$")
        )
        importer.action("Edit tags").click()
        expect(importer.detail.get_by_role("button", name="Save & Accept")).to_be_visible()
        run.check(
            importer.band.get_by_role("button", name="Save & Accept").count() == 0,
            "the manual edit form sits under the band, not in it",
            pg,
        )
        # The tag comparison follows the form: names not in the artist show under it.
        importer.detail.get_by_label("Artist", exact=True).fill("Daft Punk & Pharrell Williams")
        separate = importer.detail.get_by_label("Separate artists", exact=True)
        separate.fill("Daft Punk; Nile Rodgers")
        proposed_artist = importer.tag_value("Artist", "proposed")
        expect(proposed_artist).to_contain_text("2 artists in Navidrome: Daft Punk, Nile Rodgers")
        importer.detail.get_by_label("Separate artists", exact=True).fill("")
        one_artist = proposed_artist.locator("[data-credit-artist]")
        expect(one_artist).to_have_text(["Daft Punk & Pharrell Williams"])
        importer.detail.get_by_role("button", name="Cancel").click()
        expect(importer.action("Accept")).to_be_visible()

        run.step("embedded mode warns that Navidrome shows the album's Folder cover")
        importer.select(scenario.EXISTING_ALBUM)
        size = scenario.EMBEDDED_COVER_SIZE
        expect(importer.cover_caption).to_have_text(
            f"{size}×{size} · kept · Navidrome will show the folder cover"
        )
        badge = importer.detail.get_by_text("Adds to Waveforms in your Library · 1 track already")
        expect(badge).to_be_visible()
        # The Existing album as a numbered tracklist, the slot this track fills marked.
        existing = importer.detail.get_by_role("region", name="Existing album")
        expect(existing.locator("li")).to_have_text(["1.Pure Tone", "2.Square Deal would go here"])

        run.step("file mode: Accept into an Existing album keeps its Folder cover")
        _set_cover_art_mode(run, pg, "file")
        importer.select(scenario.EXISTING_ALBUM)
        size = scenario.FOLDER_COVER_SIZE
        expect(importer.cover_caption).to_have_text(
            f"{size}×{size} · kept · embedded will be cleared"
        )
        importer.action("Accept").click()
        importer.gone(scenario.EXISTING_ALBUM.title)
        album = library_dir / "The Oscillators" / "Waveforms"
        accepted = album / "02 - Square Deal.flac"
        run.check(accepted.is_file(), "the track landed in the Existing album's folder", pg)
        run.check(
            accepted.is_file() and read_front_cover(accepted) is None,
            "file mode cleared the accepted file's Embedded cover",
            pg,
        )
        run.check(
            sorted(p.name for p in album.iterdir() if p.suffix == ".png") == ["folder.png"]
            and (library_dir / scenario.FOLDER_COVER).read_bytes() == scenario.FOLDER_COVER_PNG,
            "file mode left the album's Folder cover alone",
            pg,
        )
        _set_cover_art_mode(run, pg, "embedded")

        run.step("Accept → already in library → Replace anyway")
        importer.select(scenario.ALREADY_IN_LIBRARY)
        expect(
            importer.detail.get_by_role("status").filter(has_text="already in your library")
        ).to_be_visible()
        with run.expect_http_errors(409):
            importer.action("Accept").click()
            expect(importer.detail.get_by_role("button", name="Replace anyway")).to_be_visible()
            importer.detail.get_by_role("button", name="Cancel").click()
            expect(importer.action("Accept")).to_be_visible()
            importer.action("Accept").click()
            importer.detail.get_by_role("button", name="Replace anyway").click()
        importer.gone(scenario.ALREADY_IN_LIBRARY.title)

        run.step("Reject → Undo from Recently handled")
        importer.select(scenario.REJECT_THEN_EDIT)
        importer.action("Reject").click()
        importer.gone(scenario.REJECT_THEN_EDIT.title)
        importer.recently_handled.click()
        expect(importer.dialog).to_be_visible()
        importer.dialog.locator("li").filter(has_text=scenario.REJECT_THEN_EDIT.title).get_by_role(
            "button", name="Undo"
        ).click()
        expect(importer.row(scenario.REJECT_THEN_EDIT.title)).to_have_count(1)
        pg.keyboard.press("Escape")
        expect(importer.dialog).to_be_hidden()

        run.step("plain Accept embeds the Candidate's cover")
        importer.select(scenario.PLAIN_ACCEPT)
        importer.action("Accept").click()
        importer.gone(scenario.PLAIN_ACCEPT.title)
        accepted = library_dir / "Sine Collective" / "Test Tones" / "01 - Four Forty.mp3"
        cover = read_front_cover(accepted) if accepted.is_file() else None
        run.check(
            cover is not None and cover.data == IDENTIFY_COVER_PNG,
            "the accepted file has the Candidate's cover embedded",
            pg,
        )
        run.check(
            pg.get_by_role("status").filter(has_text="without a cover").count() == 0,
            "no cover warning after a good Accept",
            pg,
        )
        run.check(
            accepted.is_file() and "REPLAYGAIN_TRACK_GAIN" in replaygain_tags(accepted),
            "the accepted file has ReplayGain track gain",
            pg,
        )
        run.check(
            pg.get_by_role("status").filter(has_text="without ReplayGain").count() == 0,
            "no ReplayGain warning after a good Accept",
            pg,
        )

        run.step("Edit tags → Save & Accept")
        importer.select(scenario.REJECT_THEN_EDIT)
        importer.action("Edit tags").click()
        importer.detail.get_by_label("Title").fill("Five Eighty (edited)")
        importer.detail.get_by_role("button", name="Save & Accept").click()
        importer.gone(scenario.REJECT_THEN_EDIT.title)
        importer.recently_handled.click()
        expect(importer.dialog.get_by_text("Five Eighty (edited)").first).to_be_visible()
        pg.keyboard.press("Escape")

        run.step("Rescan")
        rescan = pg.get_by_role("button", name="Rescan folder")
        rescan.click()
        expect(rescan).to_be_enabled()
        expect(importer.rows).to_have_count(len(scenario.INCOMING) - 4)
        pg.context.close()


def _cover_shown(where: Locator) -> str:
    """What a place shows instead of the no-cover placeholder, for a failure message."""
    if where.count() == 0:
        return "it isn't on the page"
    return where.first.evaluate(
        """el => {
          const img = el.querySelector('img')
          const text = (el.textContent || '').trim().slice(0, 80)
          if (!img) return `no image, text "${text}"`
          const state = !img.complete ? 'still loading' : img.naturalWidth ? 'loaded' : 'broken'
          return `an image (${img.src.slice(0, 40)}…, ${state}), text "${text}"`
        }"""
    )


def _set_cover_art_mode(run: SmokeRun, pg: Page, mode: str) -> None:
    """Switch the Cover art mode setting, then reload: the importer reads it once per visit."""
    response = pg.request.put(
        f"{run.base_url}/api/settings/library.cover_art_mode", data={"value": mode}
    )
    run.check(response.ok, f"Cover art mode switched to {mode}", pg)
    pg.reload()


def check_library_candidate(run: SmokeRun, browser: Browser) -> None:
    """The album linked from its files' tags shows its Missing track; the Incoming track that is
    that recording gets a Library Candidate, on top, saying it fills the track."""
    with run.group("importer library candidate"):
        pg = run.new_page(browser, 1440, 900, "light")
        album = scenario.LINKED_TRACK.tags.album

        run.step("the linked album shows its Missing track (its tracklist is now cached)")
        pg.goto(f"{run.base_url}/library")
        pg.get_by_role("button", name=album, exact=True).click()
        expect(pg.get_by_label("Release", exact=True)).to_contain_text("from the files' tags")
        expect(
            pg.get_by_role("row", name=f"Missing track: {scenario.LINKED_MISSING}")
        ).to_be_visible()

        run.step("the Incoming track gets the Library Candidate first")
        pg.goto(f"{run.base_url}/importer")
        importer = ImporterPage(pg)
        importer.select(scenario.LIBRARY_CANDIDATE)
        first = importer.candidates.first
        expect(first).to_contain_text(f"Into {album} (your Library)")
        # It wears the joining badge (importer-backlog 42); the Candidates that join nothing don't.
        expect(first.locator("[data-joining-badge]")).to_have_text(
            f"+Adds to {album} in your Library · fills track 2"
        )
        others = importer.candidates.filter(has_not_text="(your Library)")
        expect(others.first).to_be_visible()
        expect(others.locator("[data-joining-badge]")).to_have_count(0)
        pg.context.close()
