-- "Giờ nào ô nhiễm nhất?": AQI trung bình theo giờ trong ngày (giờ Việt Nam), các giờ đã qua.
select
    f.location_id,
    l.province_name,
    l.region,
    f.hour_of_day,
    h.time_of_day,
    round(avg(f.us_aqi)::numeric, 1) as avg_aqi,
    round(avg(f.pm2_5)::numeric, 1)  as avg_pm2_5,
    count(f.us_aqi)                  as n_hours
from {{ ref('fct_air_quality_hourly') }} f
join {{ ref('dim_location') }} l on l.location_id = f.location_id
join {{ ref('dim_hour') }} h on h.hour_of_day = f.hour_of_day
where f.observed_at <= now()
group by 1, 2, 3, 4, 5
