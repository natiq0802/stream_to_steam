-- One row per game per hour: Steam players next to Twitch viewers.
-- A full outer join keeps the hour even if one of the two sources failed.
with games as (

    select * from {{ ref('tracked_games') }}

),

steam as (

    select * from {{ ref('int_steam__players_hourly') }}

),

twitch as (

    select
        games.steam_appid,
        viewers.*
    from {{ ref('int_twitch__viewers_hourly') }} as viewers
    inner join games using (twitch_game_id)

),

joined as (

    select
        coalesce(steam.steam_appid, twitch.steam_appid) as steam_appid,
        coalesce(steam.snapshot_hour, twitch.snapshot_hour) as snapshot_hour,
        steam.player_count as steam_players,
        twitch.twitch_viewers,
        twitch.live_streams,
        twitch.top_stream_viewers,
        twitch.stream_languages
    from steam
    full outer join twitch
        on steam.steam_appid = twitch.steam_appid
        and steam.snapshot_hour = twitch.snapshot_hour

)

select
    concat(cast(joined.steam_appid as string), '-', format_timestamp('%Y%m%d%H', joined.snapshot_hour))
        as game_hour_id,
    joined.steam_appid,
    games.twitch_game_id,
    games.name as game_name,
    joined.snapshot_hour,
    joined.steam_players,
    joined.twitch_viewers,
    joined.live_streams,
    joined.top_stream_viewers,
    joined.stream_languages,
    safe_divide(joined.twitch_viewers, joined.steam_players) as viewers_per_player,
    safe_divide(joined.top_stream_viewers, joined.twitch_viewers) as top_stream_share
from joined
inner join games using (steam_appid)
