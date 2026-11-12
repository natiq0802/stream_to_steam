import json
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from stream_to_steam.extract import steam

FETCHED_AT = datetime(2026, 11, 12, 19, 0, 0, tzinfo=UTC)


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, payload):
        self._payload = payload

    def get(self, url, params, timeout):
        return FakeResponse(self._payload)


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


def test_write_records_partitions_by_date(tmp_path):
    records = [{"appid": 730}, {"appid": 570}]
    out_path = steam.write_records(records, FETCHED_AT, raw_dir=tmp_path)
    assert out_path == tmp_path / "date=2026-11-12" / "20261112T190000Z.jsonl"
    assert [json.loads(line) for line in out_path.read_text().splitlines()] == records


def test_tracked_games_file_loads():
    appids = steam.load_tracked_appids()
    assert 730 in appids
    assert len(appids) == len(set(appids))
