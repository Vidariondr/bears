from bears.tests.smoke.screenshot import shot_name


def test_a_path_names_its_png():
    assert shot_name("/library") == "library.png"


def test_a_query_joins_the_name():
    assert shot_name("/discovery/search?q=avicii") == "discovery-search-q-avicii.png"


def test_the_phone_shot_has_a_suffix():
    assert shot_name("/library", phone=True) == "library-phone.png"


def test_the_root_path_is_home():
    assert shot_name("/") == "home.png"


def test_odd_characters_collapse_to_one_dash():
    assert shot_name("/discovery/search?q=Daft Punk&type=album") == (
        "discovery-search-q-daft-punk-type-album.png"
    )


def test_the_dark_shot_has_a_suffix():
    assert shot_name("/library", phone=True, dark=True) == "library-phone-dark.png"
