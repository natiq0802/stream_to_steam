-- One player count per game per hour. If the extractor ran more than once
-- in an hour, keep the latest run.
--
-- snapshot_date is in the window's partition so that a date filter applied
-- by a downstream model can be pushed down to the raw files.
select
    steam_appid,
    snapshot_date,
    snapshot_hour,
    player_count,
    fetched_at
from {{ ref('stg_steam__player_counts') }}
qualify row_number() over (
    partition by steam_appid, snapshot_date, snapshot_hour
    order by fetched_at desc
) = 1
