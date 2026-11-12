-- Roll streams up to one row per game per hour. If the extractor ran more
-- than once in an hour, use only the latest run's streams.
--
-- snapshot_date is in the window's partition and the grouping so that a date
-- filter applied by a downstream model can be pushed down to the raw files.
with latest_run as (

    select *
    from {{ ref('stg_twitch__streams') }}
    qualify fetched_at = max(fetched_at) over (
        partition by twitch_game_id, snapshot_date, snapshot_hour
    )

)

select
    twitch_game_id,
    snapshot_date,
    snapshot_hour,
    fetched_at,
    count(*) as live_streams,
    sum(viewer_count) as twitch_viewers,
    max(viewer_count) as top_stream_viewers,
    count(distinct language) as stream_languages
from latest_run
group by twitch_game_id, snapshot_date, snapshot_hour, fetched_at
