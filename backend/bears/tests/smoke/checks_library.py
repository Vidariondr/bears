"""Library smoke checks: the album table shows the seeded library, an album expands to its
tracks, and search and the artist filter narrow the table; then a track edit in the track modal
and Change cover on the coverless album, each undone again, Find Release links an album and
Unlink takes it back, Link all albums proposes a Release that Link checked links and Unlink
takes back, Spelled two ways hides and flags its seeded pair again and opens Rename artist on
it (cancelled), Gather gathers the Scattered album and Undo scatters it again, and the Leftover
folder is deleted and put back by Undo, so the library ends as seeded.
"""

import re

from playwright.sync_api import Browser, expect

from bears.tests.smoke import scenario
from bears.tests.smoke.fake_releases import DEEZER_ID, RELEASE_MISSING
from bears.tests.smoke.harness import SmokeRun


def check_album_table(run: SmokeRun, browser: Browser) -> None:
    with run.group("library album table"):
        for scheme in ("light", "dark"):
            for size, width, height in (("desktop", 1440, 900), ("phone", 390, 844)):
                pg = run.new_page(browser, width, height, scheme)
                tags = scenario.LIBRARY_TRACK.tags

                run.step(f"{scheme} {size}: the seeded album is listed with its cover")
                pg.goto(f"{run.base_url}/library")
                album = pg.get_by_role("button", name=tags.album)
                expect(album).to_be_visible()
                row = pg.locator("tr").filter(has=album)
                expect(row.get_by_role("img", name="cover art")).to_be_visible()
                coverless = pg.locator("tr").filter(
                    has=pg.get_by_role("button", name=scenario.COVERLESS_LIBRARY_TRACK.tags.album)
                )
                expect(coverless.get_by_role("img", name="No cover art")).to_be_visible()

                run.step(f"{scheme} {size}: the album expands to its tracks")
                album.click()
                expect(album).to_have_attribute("aria-expanded", "true")
                tracks = pg.get_by_role("table", name=f"Tracks of {tags.album}")
                expect(tracks.get_by_text(tags.title, exact=True)).to_be_visible()

                run.step(f"{scheme} {size}: search narrows the table")
                search = pg.get_by_label("Search the library")
                search.fill("no such album anywhere")
                expect(pg.get_by_text("No albums match.")).to_be_visible()
                search.fill(tags.title)
                expect(album).to_be_visible()
                search.fill("")

                run.step(f"{scheme} {size}: an artist filters the table")
                row.locator("button:visible", has_text=tags.artist).click()
                strip = pg.get_by_label("Artist", exact=True)
                expect(strip).to_contain_text(tags.artist)
                expect(strip).to_contain_text("1 album")
                strip.get_by_role("button", name="Show every artist").click()
                expect(strip).to_be_hidden()

                scroll_width = pg.evaluate("document.documentElement.scrollWidth")
                run.check(
                    scroll_width <= width,
                    f"horizontal page scroll ({scroll_width}px wide at {width}px)",
                    pg,
                )
                pg.context.close()


def check_preview_player(run: SmokeRun, browser: Browser) -> None:
    with run.group("library preview player"):
        for size, width, height in (("desktop", 1440, 900), ("phone", 390, 844)):
            pg = run.new_page(browser, width, height, "light")
            first = scenario.LIBRARY_TRACK.tags
            second = scenario.COVERLESS_LIBRARY_TRACK.tags
            player = pg.get_by_role("region", name="Preview player")

            run.step(f"{size}: a track's play button opens the floating player, playing it")
            pg.goto(f"{run.base_url}/library")
            pg.get_by_role("button", name=first.album).click()
            pg.get_by_role("button", name=f"Play {first.title}").click()
            expect(player).to_be_visible()
            expect(player).to_contain_text(first.title)
            expect(player).to_contain_text(first.artist)
            pg.wait_for_function("document.querySelector('audio').currentTime > 0")
            box = player.bounding_box()
            run.check(
                box["x"] >= 0
                and box["x"] + box["width"] <= width
                and box["y"] + box["height"] <= height,
                "the player sits inside the viewport",
                pg,
            )

            run.step(f"{size}: another album's track switches it, still one player")
            pg.get_by_role("button", name=second.album).click()  # collapses the first album
            expect(player).to_contain_text(first.title)
            pg.get_by_role("button", name=f"Play {second.title}").click()
            expect(player).to_contain_text(second.title)
            run.check(
                pg.evaluate("document.querySelectorAll('audio').length") == 1,
                "one audio player on the page",
                pg,
            )
            pg.wait_for_function(
                "(() => { const a = document.querySelector('audio');"
                " return !a.paused && a.currentTime > 0 })()"
            )

            run.step(f"{size}: ✕ closes the player")
            player.get_by_role("button", name="Close player").click()
            expect(player).to_be_hidden()
            run.check(
                pg.evaluate("document.querySelectorAll('audio').length") == 0,
                "closing the player removes it",
                pg,
            )
            pg.context.close()


def check_find_release(run: SmokeRun, browser: Browser) -> None:
    """Find Release on an unlinked album (the fake sources in `fake_releases.py`): searched on
    desktop, pasted on phone; Link shows the Missing track, Unlink takes it back."""
    with run.group("library find release"):
        for size, width, height in (("desktop", 1440, 900), ("phone", 390, 844)):
            pg = run.new_page(browser, width, height, "light")
            album = scenario.COVERLESS_LIBRARY_TRACK.tags.album
            release_line = pg.get_by_label("Release", exact=True)
            missing_row = pg.get_by_role("row", name=f"Missing track: {RELEASE_MISSING}")

            run.step(f"{size}: an unlinked album offers Find Release")
            pg.goto(f"{run.base_url}/library")
            pg.get_by_role("button", name=album, exact=True).click()
            expect(release_line).to_contain_text("No Release linked")
            release_line.get_by_role("button", name="Find Release").click()
            dialog = pg.get_by_role("dialog", name="Find Release")
            expect(dialog).to_be_visible()
            preview = dialog.get_by_role("region", name="Release preview")

            if size == "desktop":
                run.step(f"{size}: both sources' results, a pick previews its tracks")
                results = dialog.get_by_role("region", name="Search results")
                expect(results.get_by_role("button")).to_have_count(2)
                expect(results.get_by_role("button").first).to_contain_text("MusicBrainz")
                results.get_by_role("button").first.click()
            else:
                run.step(f"{size}: a pasted Deezer link previews its tracks")
                dialog.get_by_label("Or paste a MusicBrainz or Deezer release link").fill(
                    f"https://www.deezer.com/album/{DEEZER_ID}"
                )
                dialog.get_by_role("button", name="Preview").click()
                expect(preview).to_contain_text("Deezer")
            expect(preview).to_contain_text("adds 1 Missing track")
            expect(preview).to_contain_text(RELEASE_MISSING)
            box = dialog.bounding_box()
            run.check(
                box["x"] >= 0 and box["x"] + box["width"] <= width,
                "the dialog fits the viewport",
                pg,
            )

            run.step(f"{size}: Link shows the Missing track in the album")
            preview.get_by_role("button", name="Link this Release").click()
            expect(dialog).to_be_hidden()
            expect(missing_row).to_be_visible()
            expect(release_line.get_by_role("button", name="Unlink")).to_be_visible()

            if size == "desktop":
                run.step(f"{size}: Write Release to files asks, then the tags carry the link")
                release_line.get_by_role("button", name="Write Release to files").click()
                write = pg.get_by_role("dialog", name="Write Release to files")
                expect(write).to_contain_text("The album's star and rating move")
                write.get_by_role("button", name="Write", exact=True).click()
                expect(write).to_be_hidden()
                expect(release_line).to_contain_text("from the files' tags")

                run.step(f"{size}: its Undo makes the link a hand link again")
                pg.get_by_text("Recent edits").click()
                recent = pg.get_by_role("list", name="Recent edits")
                expect(recent).to_contain_text(f"Write Release to “{album}”")
                recent.get_by_role("button", name="Undo").first.click()
                recent.get_by_role("button", name="Undo anyway").click()
                expect(recent).to_contain_text("Undone")
                expect(release_line).to_be_hidden()  # the album has a new id: it closed
                pg.get_by_role("button", name=album, exact=True).click()
                expect(release_line.get_by_role("button", name="Unlink")).to_be_visible()

            run.step(f"{size}: Unlink takes the link and its Missing track away")
            release_line.get_by_role("button", name="Unlink").click()
            expect(release_line).to_contain_text("No Release linked")
            expect(missing_row).to_be_hidden()
            pg.context.close()


def check_link_all(run: SmokeRun, browser: Browser) -> None:
    """Link all albums proposes the fake sources' Release for the coverless album (the others
    don't fit it); the review shows it pre-checked with its tracklist, Link checked links it,
    and the row's Unlink takes it back."""
    with run.group("library link all"):
        pg = run.new_page(browser, 1440, 900, "light")
        album = scenario.COVERLESS_LIBRARY_TRACK.tags.album
        title = pg.get_by_role("button", name=album, exact=True)
        row = pg.locator("tr").filter(has=title)

        run.step("Link all albums proposes a Release")
        pg.goto(f"{run.base_url}/library")
        pg.get_by_role("button", name="Link all albums").click()
        chip = pg.get_by_role("button", name="Release proposed · 1")
        expect(chip).to_be_visible(timeout=30_000)

        run.step("the review lists it pre-checked, with the Missing track it adds")
        chip.click()
        checkbox = row.get_by_role("checkbox")
        expect(checkbox).to_be_checked()
        expect(row).to_contain_text("+1 Missing track")

        run.step("expanding shows the Release next to the files")
        title.click()
        expect(
            pg.get_by_role("region", name="Proposed Release next to your files")
        ).to_contain_text(RELEASE_MISSING)
        title.click()

        run.step("Link checked links it; the row stays as Linked")
        pg.get_by_role("button", name="Link checked · 1").click()
        expect(row).to_contain_text("Linked")

        run.step("Unlink takes it back")
        row.get_by_role("button", name="Unlink").click()
        expect(row.get_by_role("button", name="Unlink")).to_be_hidden()
        expect(row).not_to_contain_text("Linked")
        pg.context.close()


def check_track_modal(run: SmokeRun, browser: Browser) -> None:
    with run.group("library track modal"):
        pg = run.new_page(browser, 1440, 900, "light")
        tags = scenario.COVERLESS_LIBRARY_TRACK.tags
        edited = f"{tags.title} (Edit)"
        tracks = pg.get_by_role("table", name=f"Tracks of {tags.album}")

        run.step("a track row opens the modal with every tag as an input")
        pg.goto(f"{run.base_url}/library")
        pg.get_by_role("button", name=tags.album).click()
        tracks.get_by_role("button", name=tags.title, exact=True).click()
        modal = pg.get_by_role("dialog", name=tags.title)
        expect(modal).to_be_visible()
        title = modal.get_by_label("Title", exact=True)
        expect(title).to_have_value(tags.title)
        expect(modal.get_by_label("Artist", exact=True)).to_have_value(tags.artist)
        expect(modal.get_by_role("button", name="Save", exact=True)).to_be_disabled()
        send = modal.get_by_role("link", name="Send to audio editor")
        expect(send).to_have_attribute("href", re.compile(r"^/audio-editor\?track=\d+$"))

        run.step("changing the title marks it, counts it and previews the move")
        title.fill(edited)
        expect(modal.get_by_role("button", name="Save 1 change")).to_be_enabled()
        expect(modal).to_contain_text("Will move to")

        run.step("Send to audio editor asks before dropping the unsaved change")
        send.click()
        expect(modal).to_contain_text("Discard your changes to this track?")
        modal.get_by_role("button", name="Keep editing").click()
        expect(modal.get_by_role("button", name="Save 1 change")).to_be_enabled()

        run.step("Save asks first (the track's Navidrome id changes), then saves")
        modal.get_by_role("button", name="Save 1 change").click()
        modal.get_by_role("button", name="Save anyway").click()
        expect(modal).to_be_hidden()
        expect(tracks.get_by_role("button", name=edited, exact=True)).to_be_visible()

        run.step("the edit is in Recent edits, and Undo puts the title back")
        pg.get_by_text("Recent edits").click()
        recent = pg.get_by_role("list", name="Recent edits")
        expect(recent).to_contain_text(f"Edit “{tags.title}”")
        recent.get_by_role("button", name="Undo").first.click()
        recent.get_by_role("button", name="Undo anyway").click()
        expect(recent).to_contain_text("Undone")
        expect(recent).not_to_contain_text("Undo: ")  # the Undo shows on the edit it undid
        expect(tracks.get_by_role("button", name=tags.title, exact=True)).to_be_visible()
        pg.context.close()


def check_redownload(run: SmokeRun, browser: Browser) -> None:
    with run.group("library redownload"):
        pg = run.new_page(browser, 1440, 900, "light")
        tags = scenario.COVERLESS_LIBRARY_TRACK.tags
        tracks = pg.get_by_role("table", name=f"Tracks of {tags.album}")

        run.step("Redownload in the track modal requests the track; its row says so")
        pg.goto(f"{run.base_url}/library")
        pg.get_by_role("button", name=tags.album, exact=True).click()
        tracks.get_by_role("button", name=tags.title, exact=True).click()
        modal = pg.get_by_role("dialog", name=tags.title)
        modal.get_by_role("button", name="Redownload").click()
        expect(modal.get_by_role("status")).to_have_text("Redownload requested")
        modal.get_by_role("button", name="Cancel").click()
        expect(modal).to_be_hidden()
        expect(tracks.get_by_text("Redownload requested")).to_be_visible()
        pg.context.close()


def check_edit_album(run: SmokeRun, browser: Browser) -> None:
    with run.group("library edit album"):
        pg = run.new_page(browser, 1440, 900, "light")
        tags = scenario.COVERLESS_LIBRARY_TRACK.tags
        renamed = f"{tags.album} (Remaster)"

        run.step("Edit album opens a form with the album's fields")
        pg.goto(f"{run.base_url}/library")
        pg.get_by_role("button", name=tags.album, exact=True).click()
        pg.get_by_role("button", name="Edit album").click()
        modal = pg.get_by_role("dialog", name=f"Edit album “{tags.album}”")
        album = modal.get_by_label("Album", exact=True)
        expect(album).to_have_value(tags.album)

        run.step("renaming the album asks first, then saves and keeps it open")
        album.fill(renamed)
        modal.get_by_role("button", name="Save 1 change").click()
        expect(modal).to_contain_text("The album's star and rating move to the new album")
        modal.get_by_role("button", name="Save anyway").click()
        expect(modal).to_be_hidden()
        expect(pg.get_by_role("table", name=f"Tracks of {renamed}")).to_be_visible()

        run.step("one Recent edits entry, and Undo puts the album name back")
        pg.get_by_text("Recent edits").click()
        recent = pg.get_by_role("list", name="Recent edits")
        expect(recent).to_contain_text(f"Edit album “{tags.album}”")
        recent.get_by_role("button", name="Undo").first.click()
        recent.get_by_role("button", name="Undo anyway").click()
        expect(recent).to_contain_text("Undone")
        expect(pg.get_by_role("button", name=tags.album, exact=True)).to_be_visible()
        pg.context.close()


def check_rename_artist(run: SmokeRun, browser: Browser) -> None:
    with run.group("library rename artist"):
        pg = run.new_page(browser, 1440, 900, "light")
        artist = scenario.COVERLESS_LIBRARY_TRACK.tags.artist
        renamed = f"{artist} Band"

        run.step("Rename artist on the artist strip previews every changed credit")
        pg.goto(f"{run.base_url}/library")
        pg.get_by_role("button", name=artist, exact=True).first.click()
        strip = pg.get_by_label("Artist", exact=True)
        strip.get_by_role("button", name="Rename artist…").click()
        modal = pg.get_by_role("dialog", name=f"Rename artist “{artist}”")
        modal.get_by_label("New name").fill(renamed)
        expect(modal).to_contain_text(f"{artist} → {renamed}")

        run.step("Rename asks once, then the strip shows the new name")
        modal.get_by_role("button", name="Rename", exact=True).click()
        expect(modal).to_contain_text("its star there is lost")
        modal.get_by_role("button", name="Rename anyway").click()
        expect(modal).to_be_hidden()
        expect(strip).to_contain_text(renamed)

        run.step("Undo from Recent edits puts the name back")
        pg.get_by_text("Recent edits").click()
        recent = pg.get_by_role("list", name="Recent edits")
        expect(recent).to_contain_text(f"Rename artist “{artist}” to “{renamed}”")
        recent.get_by_role("button", name="Undo").first.click()
        # The album has no album artist, so Navidrome names it after its track artist: the
        # album's id changes back, and Undo asks first.
        prompt = recent.get_by_role("alert")
        expect(prompt).to_contain_text("star and rating move")
        prompt.get_by_role("button", name="Undo anyway").click()
        expect(recent).to_contain_text("Undone")
        pg.context.close()


def check_spelled_two_ways(run: SmokeRun, browser: Browser) -> None:
    """The seeded pair: the line, its panel, Not the same artist and Flag again (so it ends as
    seeded), and Use this spelling opening Rename artist's preview, cancelled."""
    with run.group("library spelled two ways"):
        pg = run.new_page(browser, 1440, 900, "light")
        kept = scenario.COVERLESS_LIBRARY_TRACK.tags.artist
        other = scenario.SPELLED_TWO_WAYS

        run.step("The line opens a panel with the pair, most tracks first")
        pg.goto(f"{run.base_url}/library")
        pg.get_by_role("button", name="1 artist is spelled two ways").click()
        rows = pg.get_by_role("list", name="Spelled two ways")
        expect(rows.get_by_role("listitem")).to_have_count(1)
        expect(rows).to_contain_text(f"{kept} · 1 track")
        expect(rows).to_contain_text(f"{other} · 1 track")

        run.step("Not the same artist hides the row; Flag again brings it back")
        rows.get_by_role("button", name="Not the same artist").click()
        expect(rows.get_by_role("listitem")).to_have_count(0)
        pg.get_by_role("button", name="Show 1 hidden").click()
        pg.get_by_role("list", name="Hidden spellings").get_by_role(
            "button", name="Flag again"
        ).click()
        expect(rows.get_by_role("listitem")).to_have_count(1)

        run.step("Use this spelling opens Rename artist's preview of the other spelling")
        rows.get_by_role("button", name=f"Use this spelling: {kept}", exact=True).click()
        modal = pg.get_by_role("dialog", name=f"Rename artist “{other}”")
        expect(modal.get_by_label("New name")).to_have_value(kept)
        expect(modal).to_contain_text(f"Edit Bay feat. {other} → Edit Bay feat. {kept}")
        expect(modal).to_contain_text(f"Merges with {kept}")
        modal.get_by_role("button", name="Cancel").click()
        expect(modal).to_be_hidden()
        pg.context.close()


def check_move_to_album(run: SmokeRun, browser: Browser) -> None:
    with run.group("library move to album"):
        pg = run.new_page(browser, 1440, 900, "light")
        tags = scenario.COVERLESS_LIBRARY_TRACK.tags
        target = scenario.LIBRARY_TRACK.tags.album

        run.step("Move to album finds the other album and asks before moving")
        pg.goto(f"{run.base_url}/library")
        pg.get_by_role("button", name=tags.album).click()
        pg.get_by_role("table", name=f"Tracks of {tags.album}").get_by_role(
            "button", name=tags.title, exact=True
        ).click()
        modal = pg.get_by_role("dialog", name=tags.title)
        modal.get_by_role("button", name="Move to album…").click()
        modal.get_by_placeholder("Album or artist").fill(target)
        modal.get_by_role("button", name=re.compile(target)).click()
        expect(modal).to_contain_text("Will move to")
        modal.get_by_role("button", name="Move anyway").click()
        expect(modal).to_be_hidden()

        run.step("the track is in the other album now")
        pg.get_by_role("button", name=target).click()
        tracks = pg.get_by_role("table", name=f"Tracks of {target}")
        expect(tracks.get_by_role("button", name=tags.title, exact=True)).to_be_visible()

        run.step("Undo from Recent edits puts it back")
        pg.get_by_text("Recent edits").click()
        recent = pg.get_by_role("list", name="Recent edits")
        expect(recent).to_contain_text(f"Move “{tags.title}” to “{target}”")
        recent.get_by_role("button", name="Undo").first.click()
        recent.get_by_role("button", name="Undo anyway").click()
        expect(recent).to_contain_text("Undone")
        expect(pg.get_by_role("button", name=tags.album, exact=True)).to_be_visible()
        pg.context.close()


def check_change_cover(run: SmokeRun, browser: Browser) -> None:
    with run.group("library change cover"):
        pg = run.new_page(browser, 1440, 900, "light")
        tags = scenario.COVERLESS_LIBRARY_TRACK.tags
        pg.goto(f"{run.base_url}/library")
        album = pg.get_by_role("button", name=tags.album)
        row = pg.locator("tr").filter(has=album)
        expect(row.get_by_role("img", name="No cover art")).to_be_visible()

        run.step("pick a cover search result for the coverless album")
        album.click()
        pg.get_by_role("button", name="Change cover").click()
        modal = pg.locator("dialog[aria-labelledby=change-cover-title]")
        note = pg.get_by_role("status").filter(has_text="Cover change")
        expect(modal).to_contain_text("embedded in every track")
        expect(modal.get_by_role("searchbox", name="Cover search")).to_have_value(
            f"{tags.artist} {tags.album}"
        )
        modal.get_by_role("button", name="Search covers").click()
        modal.locator("button[data-cover-tile]").filter(has_text="From iTunes").click()
        expect(modal).to_be_hidden()
        expect(note).to_contain_text("Cover changed.")
        expect(row.get_by_role("img", name="cover art")).to_be_visible()

        run.step("Undo puts the album back to no cover")
        note.get_by_role("button", name="Undo").click()
        expect(note).to_contain_text("Cover change undone.")
        expect(row.get_by_role("img", name="No cover art")).to_be_visible()
        pg.context.close()


def check_gather(run: SmokeRun, browser: Browser) -> None:
    """Gather on the Scattered album: the preview names both folders, Gather moves the files
    into one, and its Undo puts them back, Scattered again."""
    with run.group("library gather"):
        pg = run.new_page(browser, 1440, 900, "light")
        album = scenario.SCATTERED_TRACKS[0].tags.album
        scattered_note = pg.get_by_text("This album's files are in 2 folders:")

        run.step("the Scattered album lists its folders and offers Gather")
        pg.goto(f"{run.base_url}/library")
        pg.get_by_role("button", name=album, exact=True).click()
        expect(scattered_note).to_be_visible()
        pg.get_by_role("button", name="Gather into one folder…").click()
        panel = pg.get_by_role("region", name="Gather into one folder")
        # Track 1 already sits where the layout puts it: only track 2 moves.
        expect(panel).to_contain_text("Move 1 track from 1 folder into")

        run.step("Gather moves the files into one folder")
        panel.get_by_role("button", name="Gather", exact=True).click()
        expect(panel).to_contain_text("Gathered 1 track into one folder.")
        expect(scattered_note).to_be_hidden()

        run.step("Undo puts every file back: Scattered again")
        panel.get_by_role("button", name="Undo").click()
        expect(panel).to_contain_text("Undone: every file is back where it was.")
        expect(scattered_note).to_be_visible()
        pg.context.close()


def check_leftover_folders(run: SmokeRun, browser: Browser) -> None:
    """The seeded Leftover folder is linked from the Library page with what's in it; Delete
    removes it (one Recent edit) and Undo brings it back; Dismiss takes it off the list (no
    Recent edit) and Bring back lists it again, as the fakes were."""
    with run.group("library leftover folders"):
        pg = run.new_page(browser, 1440, 900, "light")
        chip = pg.get_by_role("button", name="Leftover folders · 1")

        run.step("the Library links its Leftover folders, each with its files")
        pg.goto(f"{run.base_url}/library")
        chip.click()
        listed = pg.get_by_role("list", name="Leftover folders")
        expect(listed).to_contain_text(scenario.LEFTOVER_FOLDER)
        expect(listed).to_contain_text("cover.png")

        run.step("Delete asks first, then deletes it as one Recent edit")
        listed.get_by_role("checkbox").check()
        pg.get_by_role("button", name="Delete…").click()
        question = pg.get_by_role("alert").filter(has_text="Delete 1 folder and 1 file?")
        question.get_by_role("button", name="Delete", exact=True).click()
        expect(chip).to_be_hidden()
        expect(listed).to_be_hidden()
        pg.get_by_text("Recent edits").click()
        recent = pg.get_by_role("list", name="Recent edits")
        line = recent.get_by_role("listitem").filter(has_text="Delete 1 Leftover folder")

        run.step("Undo puts the folder back")
        line.get_by_role("button", name="Undo").click()
        expect(line).to_contain_text("Undone")
        expect(chip).to_be_visible()
        edits_before = recent.get_by_role("listitem").count()

        run.step("Dismiss takes it off the list, not as a Recent edit; Bring back lists it again")
        listed.get_by_role("button", name=f"Dismiss {scenario.LEFTOVER_FOLDER}").click()
        expect(chip).to_be_hidden()
        expect(listed).to_be_hidden()
        pg.get_by_role("button", name="Dismissed folders (1)").click()
        dismissed = pg.get_by_role("list", name="Dismissed folders")
        expect(dismissed).to_contain_text(scenario.LEFTOVER_FOLDER)
        expect(recent.get_by_role("listitem")).to_have_count(edits_before)
        dismissed.get_by_role("button", name=f"Bring back {scenario.LEFTOVER_FOLDER}").click()
        expect(chip).to_be_visible()  # the fakes are as they were
        expect(listed).to_contain_text(scenario.LEFTOVER_FOLDER)
        expect(pg.get_by_role("button", name="Dismissed folders (1)")).to_be_hidden()
        pg.context.close()
