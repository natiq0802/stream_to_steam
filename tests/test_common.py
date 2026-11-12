import json
from datetime import UTC, datetime

from stream_to_steam.extract import common

FETCHED_AT = datetime(2026, 11, 12, 19, 0, 0, tzinfo=UTC)


def test_write_records_partitions_by_date(tmp_path):
    records = [{"appid": 730}, {"appid": 570}]
    out_path = common.write_records(records, FETCHED_AT, tmp_path)
    assert out_path == tmp_path / "date=2026-11-12" / "20261112T190000Z.jsonl"
    assert [json.loads(line) for line in out_path.read_text().splitlines()] == records


def test_tracked_games_have_unique_ids_on_both_platforms():
    games = common.load_tracked_games()
    assert games
    for column in ("steam_appid", "twitch_game_id"):
        ids = [int(game[column]) for game in games]
        assert len(ids) == len(set(ids))
