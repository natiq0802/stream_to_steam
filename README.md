# stream_to_steam

An hourly batch pipeline that tracks Twitch viewership and Steam player counts
for the same games, to see whether streams lead to players.

## Status

Work in progress. So far: the Steam player-count extractor, which lands raw
JSON locally.

## Run it

```bash
uv sync
uv run python -m stream_to_steam.extract.steam
uv run pytest
```

Raw files land under `data/raw/steam/player_counts/`, one file per run.
The games tracked are listed in `config/tracked_games.csv`.
