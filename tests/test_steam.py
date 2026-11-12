from datetime import UTC, datetime

import pytest
from fakes import FakeSession
from pydantic import ValidationError

from stream_to_steam.extract import steam

FETCHED_AT = datetime(2026, 11, 12, 19, 0, 0, tzinfo=UTC)


def test_fetch_keeps_raw_payload_and_adds_metadata():
    payload = {"response": {"player_count": 951822, "result": 1}}
    record = steam.fetch_player_count(FakeSession(payload), 730, FETCHED_AT)
    assert record == {
        "appid": 730,
        "fetched_at": "2026-11-12T19:00:00+00:00",
        "payload": payload,
    }


@pytest.mark.parametrize(
    "payload",
    [
        {"response": {"result": 42}},  # Steam's shape for an unknown app
        {"response": {"player_count": -5, "result": 1}},
        {},
    ],
)
def test_fetch_rejects_unexpected_payloads(payload):
    with pytest.raises(ValidationError):
        steam.fetch_player_count(FakeSession(payload), 730, FETCHED_AT)
