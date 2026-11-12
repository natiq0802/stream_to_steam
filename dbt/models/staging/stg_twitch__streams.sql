-- Rename Twitch's columns so IDs say what they identify.
select
    id as stream_id,
    user_id as streamer_id,
    user_login as streamer_login,
    game_id as twitch_game_id,
    viewer_count,
    language,
    is_mature,
    started_at,
    fetched_at,
    timestamp_trunc(fetched_at, hour) as snapshot_hour,
    date as snapshot_date
from {{ source('raw', 'twitch_streams') }}
