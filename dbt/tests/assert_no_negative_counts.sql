-- Fails if any count in the mart is negative. A test passes when it returns no rows.
select *
from {{ ref('fct_game_popularity_hourly') }}
where steam_players < 0
    or twitch_viewers < 0
    or live_streams < 0
