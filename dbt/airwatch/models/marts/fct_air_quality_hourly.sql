-- Grain: một tỉnh trong một giờ. Incremental: chỉ xử lý các dòng raw vừa được nạp lại.
{{ config(
    materialized='incremental',
    unique_key=['location_id', 'observed_at'],
    incremental_strategy='delete+insert'
) }}

with aq as (
    select * from {{ ref('stg_air_quality_hourly') }}
    {% if is_incremental() %}
    where loaded_at > (select coalesce(max(loaded_at), '1900-01-01') from {{ this }})
    {% endif %}
)

select
    aq.location_id,
    aq.observed_at,
    aq.observed_at_local,
    to_char(aq.observed_at_local, 'YYYYMMDD')::int as date_key,
    extract(hour from aq.observed_at_local)::int  as hour_of_day,
    aq.pm2_5,
    aq.pm10,
    aq.ozone,
    aq.no2,
    aq.so2,
    aq.co,
    aq.us_aqi,
    cat.aqi_category_key,
    aq.is_forecast,
    aq.source,
    aq.fetched_at,
    aq.loaded_at
from aq
left join {{ ref('dim_aqi_category') }} cat
  on round(aq.us_aqi) between cat.min_aqi and cat.max_aqi
