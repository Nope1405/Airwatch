-- Grain: một tỉnh trong một giờ.
{{ config(
    materialized='incremental',
    unique_key=['location_id', 'observed_at'],
    incremental_strategy='delete+insert'
) }}

select
    location_id,
    observed_at,
    observed_at_local,
    to_char(observed_at_local, 'YYYYMMDD')::int as date_key,
    extract(hour from observed_at_local)::int  as hour_of_day,
    temperature,
    humidity,
    precipitation,
    wind_speed,
    wind_direction,
    is_forecast,
    source,
    fetched_at,
    loaded_at
from {{ ref('stg_weather_hourly') }}
{% if is_incremental() %}
where loaded_at > (select coalesce(max(loaded_at), '1900-01-01') from {{ this }})
{% endif %}
