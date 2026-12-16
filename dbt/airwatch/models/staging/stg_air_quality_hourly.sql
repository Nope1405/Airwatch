select
    location_id,
    observed_at,
    observed_at at time zone '{{ var("vn_timezone") }}' as observed_at_local,
    pm2_5,
    pm10,
    ozone,
    nitrogen_dioxide as no2,
    sulphur_dioxide  as so2,
    carbon_monoxide  as co,
    us_aqi,
    -- Lần lấy cuối cùng, giờ này vẫn còn ở tương lai => giá trị là dự báo
    observed_at > fetched_at as is_forecast,
    source,
    fetched_at,
    loaded_at
from {{ source('raw', 'air_quality_hourly') }}
