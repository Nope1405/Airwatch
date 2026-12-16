-- Đủ dữ liệu: mỗi tỉnh đủ 24 giờ mỗi ngày (UTC) cho các ngày ĐÃ QUA, trong 7 ngày gần nhất
-- và từ ngày đầu tiên có dữ liệu. Thiếu giờ (máy tắt, API lỗi) thì cảnh báo, không chặn pipeline.
{{ config(severity='warn') }}
with bounds as (
    select greatest(min(observed_at)::date + 1, current_date - 7) as first_day
    from {{ ref('fct_air_quality_hourly') }}
),
days as (
    select d::date as day
    from bounds, generate_series(bounds.first_day, current_date - 1, interval '1 day') as d
),
counts as (
    select location_id, (observed_at at time zone 'UTC')::date as day, count(*) as hours
    from {{ ref('fct_air_quality_hourly') }}
    group by 1, 2
)
select l.location_id, d.day, coalesce(c.hours, 0) as hours
from {{ ref('dim_location') }} l
cross join days d
left join counts c on c.location_id = l.location_id and c.day = d.day
where coalesce(c.hours, 0) < 24
