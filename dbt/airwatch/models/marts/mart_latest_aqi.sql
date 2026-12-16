-- Chỉ số mới nhất (không phải dự báo) của mỗi tỉnh. Bot /now và API /aqi/latest đọc bảng này.
with ranked as (
    select
        f.*,
        row_number() over (partition by f.location_id order by f.observed_at desc) as rn
    from {{ ref('fct_air_quality_hourly') }} f
    where f.observed_at <= now()
      and f.us_aqi is not null
)
select
    l.location_id,
    l.province_name,
    l.region,
    l.latitude,
    l.longitude,
    r.observed_at,
    r.observed_at_local,
    r.us_aqi,
    r.pm2_5,
    r.pm10,
    c.aqi_category_key,
    c.category_name,
    c.color_hex,
    c.advice,
    r.fetched_at
from ranked r
join {{ ref('dim_location') }} l on l.location_id = r.location_id
left join {{ ref('dim_aqi_category') }} c on c.aqi_category_key = r.aqi_category_key
where r.rn = 1
