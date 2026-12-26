"""HTTP seam: the review page's warning that the cover Accept will put on the track isn't square
(importer-backlog 41). That cover is the Chosen cover when there is one, else the Embedded cover;
the warning gives its size, and a square pick makes it go."""

from bears.tests.core.sized_images import jpeg, png

WIDE = "This cover isn't square (1280 × 720)."


async def _served(client) -> dict:
    return (await client.get("/api/importer/pending")).json()[0]


async def test_a_wide_embedded_cover_is_warned_about_until_a_square_one_is_chosen(
    client, incoming, covers
):
    served, _ = covers
    served["https://covers.test/itunes.jpg"] = jpeg(1200, 1200)
    await incoming(embedded=jpeg(1280, 720))

    assert (await _served(client))["cover_warning"] == WIDE

    picked = await client.put(
        "/api/importer/pending/p1/chosen-cover",
        json={"kind": "candidate", "candidate_id": "itunes"},
    )
    assert picked.json()["cover_warning"] is None
    assert (await _served(client))["cover_warning"] is None


async def test_a_wide_chosen_cover_is_warned_about(client, incoming, covers):
    served, _ = covers
    served["https://covers.test/deezer.jpg"] = png(1280, 720)
    await incoming(embedded=png(1000, 1000))

    picked = await client.put(
        "/api/importer/pending/p1/chosen-cover",
        json={"kind": "candidate", "candidate_id": "deezer"},
    )

    assert picked.json()["cover_warning"] == WIDE


async def test_a_square_embedded_cover_is_not_warned_about(client, incoming):
    await incoming(embedded=jpeg(1000, 1000, progressive=True))

    assert (await _served(client))["cover_warning"] is None


async def test_no_cover_is_not_warned_about(client, incoming):
    await incoming()

    assert (await _served(client))["cover_warning"] is None


async def test_a_cover_whose_size_cant_be_read_is_not_warned_about(client, incoming):
    await incoming(embedded=b"\xff\xd8\xff\xe0" + b"no frame header" * 10)

    assert (await _served(client))["cover_warning"] is None
