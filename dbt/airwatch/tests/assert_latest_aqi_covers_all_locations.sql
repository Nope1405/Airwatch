-- Tỉnh nào không có chỉ số mới nhất => bot /now sẽ thiếu tỉnh đó.
{{ config(severity='warn') }}
select l.location_id
from {{ ref('dim_location') }} l
left join {{ ref('mart_latest_aqi') }} m on m.location_id = l.location_id
where m.location_id is null
