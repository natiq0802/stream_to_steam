-- One player count per game per hour. If the extractor ran more than once
-- in an hour, keep the latest run.
select
    steam_appid,
    snapshot_hour,
    player_count,
    fetched_at
from {{ ref('stg_steam__player_counts') }}
qualify row_number() over (
    partition by steam_appid, snapshot_hour
    order by fetched_at desc
) = 1
