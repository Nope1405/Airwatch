-- Dự báo các giờ sắp tới (bot /forecast, API /aqi/forecast)
select
    f.location_id,
    l.province_name,
    f.observed_at,
    f.observed_at_local,
    f.us_aqi,
    f.pm2_5,
    c.category_name,
    c.color_hex,
    f.fetched_at
from {{ ref('fct_air_quality_hourly') }} f
join {{ ref('dim_location') }} l on l.location_id = f.location_id
left join {{ ref('dim_aqi_category') }} c on c.aqi_category_key = f.aqi_category_key
where f.observed_at > now()
  and f.us_aqi is not null
