"""The importer page's parts, by what they are rather than how they're found: the one place the
smoke checks keep its selectors."""

from pathlib import Path
from typing import Literal

from playwright.sync_api import Locator, Page, expect

from bears.tests.smoke.scenario import Track


class ImporterPage:
    def __init__(self, pg: Page) -> None:
        self.pg = pg
        incoming_list = pg.locator("[data-incoming-list]")
        # One button per Incoming track in the list, Incoming album boxes and Single tracks alike.
        self.rows = incoming_list.locator("li button")
        # One box per Incoming album (its rows are its members), then the Single tracks box.
        self.album_boxes = incoming_list.locator("[data-incoming-album]")
        self.single_tracks = incoming_list.locator("[data-single-tracks]")
        # "N picked · Review as an album", once two or more single tracks are ticked.
        self.picked_bar = incoming_list.locator("[data-picked-bar]")
        self.hand_grouped = incoming_list.locator("[data-grouped-by-hand]")
        # The album panel: its album Candidate rows and its Tracks column.
        self.album_candidates = pg.locator("[data-album-candidate]")
        self.album_tracks = pg.get_by_role("region", name="Tracks")
        # The file opened inline in the album panel (its track picker, player, tags).
        self.member_detail = pg.locator("[data-member-detail]")
        self.selected_row = incoming_list.locator("[aria-current=true]")
        self.band = pg.locator("section header")
        # "Inside the file · 700×700 · kept": the cover Accept will produce.
        self.cover_caption = self.band.locator("[data-cover-caption]")
        self.detail = self.band.locator("xpath=..")
        # Current next to Proposed per field; `tag_value` picks one value in it.
        self.tag_changes = pg.get_by_role("table", name="Tag changes")
        self.tag_panel = self.tag_changes.locator("xpath=..")
        # Cover tiles are toggle buttons too (the Chosen cover is pressed); not Candidates.
        self.candidates = pg.locator("section button[aria-pressed]:not([data-cover-tile])")
        # The Recently handled modal, and the Change cover modal with one button per cover tile.
        self.dialog = pg.locator("dialog[aria-labelledby=recently-handled-title]")
        self.change_cover = pg.locator("dialog[aria-labelledby=change-cover-title]")
        self.cover_tiles = self.change_cover.locator("button[data-cover-tile]")
        self.recently_handled = pg.get_by_role("button", name="Recently handled (")

    def album_heading(self, box: Locator) -> Locator:
        """An Incoming album box's heading, which opens its album panel."""
        return box.locator("[data-album-heading]")

    def pick(self, title: str) -> Locator:
        """A single track's tick box for grouping by hand."""
        return self.single_tracks.locator("li").filter(has_text=title).locator("[data-pick]")

    def album_file(self, file_name: str) -> Locator:
        """A file's row in the album panel's Tracks column; clicking it opens it inline."""
        return self.album_tracks.locator(f"[data-album-file='{file_name}']")

    def album_track(self, number: int) -> Locator:
        """The album panel's Release track numbered `number` (on a one-disc Release)."""
        return self.album_tracks.locator(f"[data-release-track='{number}']")

    def row(self, title: str) -> Locator:
        return self.rows.filter(has_text=title)

    def select(self, track: Track) -> None:
        """Open the Incoming track and wait until the band shows it, and its player has read the
        file's metadata (or given up, or there is none): an Accept or Reject sent sooner moves
        the file while the player still asks for it, a 404 in the console (#38)."""
        self.row(track.title).click()
        expect(self.band.locator("h2")).to_have_text(Path(track.filename).name)
        self.pg.wait_for_function(
            "band => { const a = band.querySelector('audio');"
            " return !a || a.readyState >= 1 || a.error !== null }",
            arg=self.band.element_handle(),
        )

    def tag_value(self, field: str, side: Literal["current", "proposed"]) -> Locator:
        """The `side` ("current" or "proposed") value of `field` ("Title") in the tag comparison."""
        row = self.tag_changes.locator("tr").filter(
            has=self.pg.get_by_role("rowheader", name=field, exact=True)
        )
        return row.locator(f"[data-tag-{side}]")

    def action(self, name: str) -> Locator:
        """A button in the band (Accept, Reject, Edit tags, Retry...)."""
        return self.band.get_by_role("button", name=name, exact=True)

    def gone(self, title: str) -> None:
        expect(self.row(title)).to_have_count(0)
