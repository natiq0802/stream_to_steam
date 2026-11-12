-- Flatten Steam's nested payload into plain columns.
select
    appid as steam_appid,
    payload.response.player_count as player_count,
    fetched_at,
    timestamp_trunc(fetched_at, hour) as snapshot_hour,
    date as snapshot_date
from {{ source('raw', 'steam_player_counts') }}
