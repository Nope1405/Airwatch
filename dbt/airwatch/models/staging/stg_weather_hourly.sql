select
    location_id,
    observed_at,
    observed_at at time zone '{{ var("vn_timezone") }}' as observed_at_local,
    temperature_2m       as temperature,
    relative_humidity_2m as humidity,
    precipitation,       -- tổng lượng mưa của GIỜ TRƯỚC ĐÓ (data_exploration.md)
    wind_speed_10m       as wind_speed,
    wind_direction_10m   as wind_direction,
    observed_at > fetched_at as is_forecast,
    source,
    fetched_at,
    loaded_at
from {{ source('raw', 'weather_hourly') }}
