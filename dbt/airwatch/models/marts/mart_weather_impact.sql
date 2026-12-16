-- AQI theo nhóm điều kiện thời tiết (có mưa hay không, gió mạnh hay yếu), theo vùng.
select
    l.region,
    i.rain_group,
    i.wind_group,
    round(avg(i.us_aqi)::numeric, 1) as avg_aqi,
    round(avg(i.pm2_5)::numeric, 1)  as avg_pm2_5,
    count(*)                         as n_hours
from {{ ref('int_air_quality_with_weather') }} i
join {{ ref('dim_location') }} l on l.location_id = i.location_id
group by 1, 2, 3
