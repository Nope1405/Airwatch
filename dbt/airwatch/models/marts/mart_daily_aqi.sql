-- Theo ngày (giờ Việt Nam) và tỉnh, chỉ các giờ đã qua.
select
    f.location_id,
    l.province_name,
    l.region,
    d.date_key,
    d.date_day,
    d.year,
    d.month,
    d.season,
    round(avg(f.us_aqi)::numeric, 1)  as avg_aqi,
    max(f.us_aqi)                     as max_aqi,
    round(avg(f.pm2_5)::numeric, 1)   as avg_pm2_5,
    max(f.pm2_5)                      as max_pm2_5,
    count(f.us_aqi)                   as hours_with_data,
    count(*) filter (where f.us_aqi > {{ var('aqi_alert_threshold') }}) as hours_over_threshold
from {{ ref('fct_air_quality_hourly') }} f
join {{ ref('dim_location') }} l on l.location_id = f.location_id
join {{ ref('dim_date') }} d on d.date_key = f.date_key
where f.observed_at <= now()
group by 1, 2, 3, 4, 5, 6, 7, 8
