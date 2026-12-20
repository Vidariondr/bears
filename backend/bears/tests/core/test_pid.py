from bears.core.pid import check_pid_impact, parse_pid_expression

DEFAULT_TRACK_EXPR = "musicbrainz_trackid|albumid,discnumber,tracknumber,title"
DEFAULT_ALBUM_EXPR = "musicbrainz_albumid|albumartistid,album,albumversion"


def test_parse_pid_expression_with_priority_and_fallback() -> None:
    expr = parse_pid_expression(DEFAULT_TRACK_EXPR)
    assert expr.priority_field == "musicbrainz_trackid"
    assert expr.fallback_fields == ("albumid", "discnumber", "tracknumber", "title")


def test_parse_pid_expression_custom_no_pipe() -> None:
    expr = parse_pid_expression("folder")
    assert expr.priority_field is None
    assert expr.fallback_fields == ("folder",)


def test_parse_pid_expression_custom_discogs() -> None:
    expr = parse_pid_expression("discogs_release_id|albumartistid,album,albumversion")
    assert expr.priority_field == "discogs_release_id"
    assert expr.fallback_fields == ("albumartistid", "album", "albumversion")


def test_mb_id_present_editing_title_does_not_change_pid() -> None:
    expr = parse_pid_expression(DEFAULT_TRACK_EXPR)
    impact = check_pid_impact(
        expr,
        current_tags={"musicbrainz_trackid": "abc-123", "title": "Old Title"},
        edited_fields={"title"},
    )
    assert impact.changes is False


def test_mb_id_absent_editing_fallback_field_changes_pid() -> None:
    expr = parse_pid_expression(DEFAULT_TRACK_EXPR)
    impact = check_pid_impact(
        expr,
        current_tags={"musicbrainz_trackid": None, "title": "Old Title"},
        edited_fields={"title"},
    )
    assert impact.changes is True


def test_editing_priority_field_directly_changes_pid() -> None:
    expr = parse_pid_expression(DEFAULT_TRACK_EXPR)
    impact = check_pid_impact(
        expr,
        current_tags={"musicbrainz_trackid": "abc-123"},
        edited_fields={"musicbrainz_trackid"},
    )
    assert impact.changes is True


def test_mb_id_absent_editing_unrelated_field_does_not_change_pid() -> None:
    expr = parse_pid_expression(DEFAULT_TRACK_EXPR)
    impact = check_pid_impact(
        expr,
        current_tags={"musicbrainz_trackid": None, "title": "Old Title"},
        edited_fields={"genre"},
    )
    assert impact.changes is False


def test_album_expr_mb_id_present_editing_album_name_does_not_change_pid() -> None:
    expr = parse_pid_expression(DEFAULT_ALBUM_EXPR)
    impact = check_pid_impact(
        expr,
        current_tags={"musicbrainz_albumid": "xyz-789", "album": "Old Album"},
        edited_fields={"album"},
    )
    assert impact.changes is False


def test_expression_without_priority_field_changes_on_any_fallback_edit() -> None:
    expr = parse_pid_expression("folder")
    impact = check_pid_impact(expr, current_tags={}, edited_fields={"folder"})
    assert impact.changes is True


def test_mb_id_absent_and_no_fallback_field_edited_says_the_field_is_absent() -> None:
    expr = parse_pid_expression(DEFAULT_ALBUM_EXPR)
    impact = check_pid_impact(
        expr,
        current_tags={"album": "Old Album"},
        edited_fields={"albumartist"},
    )
    assert impact.changes is False
    assert impact.reason == (
        "priority field 'musicbrainz_albumid' is absent, so the PID falls back to "
        "['album', 'albumartistid', 'albumversion'], which this edit doesn't change"
    )


def test_mb_id_present_and_untouched_keeps_its_reason() -> None:
    expr = parse_pid_expression(DEFAULT_TRACK_EXPR)
    impact = check_pid_impact(
        expr,
        current_tags={"musicbrainz_trackid": "abc-123", "title": "Old Title"},
        edited_fields={"title"},
    )
    assert impact.changes is False
    assert impact.reason == "priority field present and untouched"
