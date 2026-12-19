"""Library smoke checks: the album table shows the seeded library, an album expands to its
tracks, and search and the artist filter narrow the table; then a track edit in the track modal
and Change cover on the coverless album, each undone again, so the library ends as seeded.
"""

import re

from playwright.sync_api import Browser, expect

from bears.tests.smoke import scenario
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
        expect(tracks.get_by_role("button", name=tags.title, exact=True)).to_be_visible()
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
