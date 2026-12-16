-- Xếp hạng tỉnh theo AQI trung bình 7 và 30 ngày gần nhất (không tính hôm nay, giờ Việt Nam).
with today as (
    select (now() at time zone '{{ var("vn_timezone") }}')::date as d
),
windows as (
    select
        m.location_id,
        m.province_name,
        m.region,
        round(avg(m.avg_aqi) filter (where m.date_day >= t.d - 7), 1)  as avg_aqi_7d,
        round(avg(m.avg_aqi) filter (where m.date_day >= t.d - 30), 1) as avg_aqi_30d,
        sum(m.hours_over_threshold) filter (where m.date_day >= t.d - 7) as hours_over_threshold_7d
    from {{ ref('mart_daily_aqi') }} m
    cross join today t
    where m.date_day < t.d
      and m.date_day >= t.d - 30
    group by 1, 2, 3
)
select
    *,
    rank() over (order by avg_aqi_7d desc nulls last)  as rank_7d,
    rank() over (order by avg_aqi_30d desc nulls last) as rank_30d
from windows
