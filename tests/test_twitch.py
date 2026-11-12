from datetime import UTC, datetime

import pytest
from fakes import FakeSession
from pydantic import ValidationError

from stream_to_steam.extract import twitch

FETCHED_AT = datetime(2026, 11, 12, 19, 0, 0, tzinfo=UTC)


def stream(stream_id, viewers=100):
    return {
        "id": stream_id,
        "user_id": "42",
        "user_login": "someone",
        "user_name": "Someone",
        "game_id": "29595",
        "game_name": "Dota 2",
        "type": "live",
        "title": "dropped by the extractor",
        "viewer_count": viewers,
        "language": "en",
        "started_at": "2026-11-12T17:00:00Z",
        "is_mature": False,
        "tags": ["English"],
        "tag_ids": [],
        "thumbnail_url": "https://example.com/thumb.jpg",
    }


def page(streams, cursor=None):
    return {"data": streams, "pagination": {"cursor": cursor} if cursor else {}}


def test_fetch_follows_cursor_and_trims_fields():
    session = FakeSession(page([stream("1", 500)], cursor="abc"), page([stream("2", 20)]))
    records, truncated = twitch.fetch_streams(session, {}, "29595", FETCHED_AT)

    assert truncated is False
    assert session.params_seen[1]["after"] == "abc"
    assert records[0] == {
        "fetched_at": "2026-11-12T19:00:00+00:00",
        "id": "1",
        "user_id": "42",
        "user_login": "someone",
        "game_id": "29595",
        "type": "live",
        "viewer_count": 500,
        "language": "en",
        "started_at": "2026-11-12T17:00:00Z",
        "is_mature": False,
    }
    assert [r["id"] for r in records] == ["1", "2"]


def test_fetch_drops_streams_repeated_across_pages():
    session = FakeSession(page([stream("1"), stream("2")], cursor="abc"), page([stream("2")]))
    records, _ = twitch.fetch_streams(session, {}, "29595", FETCHED_AT)
    assert [r["id"] for r in records] == ["1", "2"]


def test_fetch_stops_at_page_cap_and_reports_truncation():
    session = FakeSession(page([stream("1")], cursor="a"), page([stream("2")], cursor="b"))
    records, truncated = twitch.fetch_streams(session, {}, "29595", FETCHED_AT, max_pages=2)
    assert truncated is True
    assert len(records) == 2


def test_fetch_handles_game_with_no_live_streams():
    records, truncated = twitch.fetch_streams(FakeSession(page([])), {}, "29595", FETCHED_AT)
    assert records == []
    assert truncated is False


def test_fetch_rejects_stream_missing_viewer_count():
    bad = stream("1")
    del bad["viewer_count"]
    with pytest.raises(ValidationError):
        twitch.fetch_streams(FakeSession(page([bad])), {}, "29595", FETCHED_AT)
