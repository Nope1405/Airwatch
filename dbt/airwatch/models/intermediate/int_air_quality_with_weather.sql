-- Ghép không khí với thời tiết cùng tỉnh, cùng giờ (chỉ các giờ đã qua) để phân tích tác động thời tiết.
-- Lưu ý: precipitation là tổng mưa của giờ trước đó.
select
    aq.location_id,
    aq.observed_at,
    aq.observed_at_local,
    aq.us_aqi,
    aq.pm2_5,
    w.temperature,
    w.humidity,
    w.precipitation,
    w.wind_speed,
    case when w.precipitation >= 0.1 then 'Có mưa' else 'Không mưa' end as rain_group,
    case
        when w.wind_speed < 10 then '1. Gió yếu (< 10 km/h)'
        when w.wind_speed < 20 then '2. Gió vừa (10–20 km/h)'
        else '3. Gió mạnh (≥ 20 km/h)'
    end as wind_group
from {{ ref('stg_air_quality_hourly') }} aq
join {{ ref('stg_weather_hourly') }} w
  on w.location_id = aq.location_id
 and w.observed_at = aq.observed_at
where aq.observed_at <= now()
  and aq.us_aqi is not null
  and w.precipitation is not null
  and w.wind_speed is not null
