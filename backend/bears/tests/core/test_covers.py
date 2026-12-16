import pytest

from bears.core.covers import (
    CoverDownloadError,
    CoverImage,
    UnsupportedImageError,
    clear_pictures,
    download_cover,
    read_front_cover,
    set_cover_fetcher,
    write_front_cover,
)
from bears.core.tags import TrackTags, UnsupportedTagFormatError, read_tags, write_tags
from bears.tests.core.picture_helpers import OTHER, add_back_cover, add_picture, back_covers

SUPPORTED = ["mp3", "flac", "m4a", "ogg", "opus"]

# Only the magic bytes matter: Bears never decodes the image.
JPEG = b"\xff\xd8\xff\xe0" + b"jpeg body" * 10
PNG = b"\x89PNG\r\n\x1a\n" + b"png body" * 10
OTHER_PNG = b"\x89PNG\r\n\x1a\n" + b"another png" * 10


def test_jpeg_and_png_are_recognised_by_their_magic_bytes():
    assert CoverImage.from_bytes(JPEG).mime == "image/jpeg"
    assert CoverImage.from_bytes(JPEG).ext == "jpg"
    assert CoverImage.from_bytes(PNG).mime == "image/png"
    assert CoverImage.from_bytes(PNG).ext == "png"


@pytest.mark.parametrize("data", [b"GIF89a....", b"<svg xmlns='...'/>", b"", b"RIFF\x00\x00WEBP"])
def test_anything_but_jpeg_or_png_is_turned_away(data):
    with pytest.raises(UnsupportedImageError):
        CoverImage.from_bytes(data)


@pytest.mark.parametrize("ext", SUPPORTED)
def test_a_fresh_file_has_no_front_cover(audio_file, ext):
    assert read_front_cover(audio_file(ext)) is None


@pytest.mark.parametrize("ext", SUPPORTED)
@pytest.mark.parametrize("data", [JPEG, PNG])
def test_a_written_front_cover_reads_back(audio_file, ext, data):
    path = audio_file(ext)

    write_front_cover(path, CoverImage.from_bytes(data))

    assert read_front_cover(path) == CoverImage.from_bytes(data)


@pytest.mark.parametrize("ext", SUPPORTED)
def test_writing_a_front_cover_replaces_the_old_one_and_keeps_tags(audio_file, ext):
    path = audio_file(ext)
    write_tags(path, TrackTags(title="Wave of Mutilation", artist="Pixies"))
    write_front_cover(path, CoverImage.from_bytes(JPEG))

    write_front_cover(path, CoverImage.from_bytes(PNG))

    assert read_front_cover(path) == CoverImage.from_bytes(PNG)
    assert read_tags(path) == TrackTags(title="Wave of Mutilation", artist="Pixies")


@pytest.mark.parametrize("ext", SUPPORTED)
def test_clearing_removes_every_picture(audio_file, ext):
    path = audio_file(ext)
    write_front_cover(path, CoverImage.from_bytes(JPEG))

    clear_pictures(path)

    assert read_front_cover(path) is None


@pytest.mark.parametrize("ext", ["mp3", "flac", "ogg", "opus"])
def test_writing_a_front_cover_leaves_a_back_cover_alone(audio_file, ext):
    path = audio_file(ext)
    add_back_cover(path, OTHER_PNG)

    write_front_cover(path, CoverImage.from_bytes(JPEG))
    write_front_cover(path, CoverImage.from_bytes(PNG))

    assert back_covers(path) == [OTHER_PNG]
    assert read_front_cover(path) == CoverImage.from_bytes(PNG)


@pytest.mark.parametrize("ext", ["mp3", "flac", "ogg", "opus"])
def test_clearing_also_removes_a_back_cover(audio_file, ext):
    path = audio_file(ext)
    add_back_cover(path, OTHER_PNG)

    clear_pictures(path)

    assert back_covers(path) == []


@pytest.mark.parametrize("ext", ["wav", "aiff"])
def test_wave_and_aiff_have_no_cover_support(audio_file, ext):
    with pytest.raises(UnsupportedTagFormatError):
        write_front_cover(audio_file(ext), CoverImage.from_bytes(JPEG))


@pytest.mark.parametrize("ext", ["mp3", "flac", "ogg", "opus"])
def test_a_picture_typed_other_counts_as_the_embedded_cover(audio_file, ext):
    # Plenty of taggers store the cover without marking it as the front cover.
    path = audio_file(ext)
    add_picture(path, PNG, OTHER, desc="")

    assert read_front_cover(path) == CoverImage.from_bytes(PNG)


@pytest.mark.parametrize("ext", ["mp3", "flac", "ogg", "opus"])
def test_a_back_cover_alone_is_not_the_embedded_cover(audio_file, ext):
    path = audio_file(ext)
    add_back_cover(path, OTHER_PNG)

    assert read_front_cover(path) is None


@pytest.fixture
def fetched():
    """Serve cover URLs from a dict instead of the network."""
    served: dict[str, bytes] = {}

    async def fetch(url: str) -> bytes:
        if url not in served:
            raise RuntimeError("404 Not Found")
        return served[url]

    set_cover_fetcher(fetch)
    yield served
    set_cover_fetcher(None)


async def test_a_downloaded_cover_is_checked_to_be_jpeg_or_png(fetched):
    fetched["https://covers.test/a.jpg"] = JPEG

    assert await download_cover("https://covers.test/a.jpg") == CoverImage.from_bytes(JPEG)


async def test_a_download_that_is_not_an_image_fails_with_a_clear_message(fetched):
    fetched["https://covers.test/a.html"] = b"<html>nope</html>"

    with pytest.raises(CoverDownloadError, match="JPEG or PNG"):
        await download_cover("https://covers.test/a.html")


async def test_a_failed_download_is_a_cover_download_error(fetched):
    with pytest.raises(CoverDownloadError):
        await download_cover("https://covers.test/missing.jpg")
