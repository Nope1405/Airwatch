-- Lịch theo giờ Việt Nam. Từ trước ngày có dữ liệu không khí (2022-08-04) đến 30 ngày tới.
with days as (
    select d::date as date_day
    from generate_series(date '2022-08-01', current_date + 30, interval '1 day') as d
),
tet as (  -- Mùng 1 Tết Nguyên đán
    select v::date as tet_day
    from (values ('2023-01-22'), ('2024-02-10'), ('2025-01-29'), ('2026-02-17'),
                 ('2027-02-06')) as t(v)
)
select
    to_char(date_day, 'YYYYMMDD')::int        as date_key,
    date_day,
    extract(year from date_day)::int          as year,
    extract(quarter from date_day)::int       as quarter,
    extract(month from date_day)::int         as month,
    'Tháng ' || extract(month from date_day)  as month_name,
    extract(isodow from date_day)::int        as day_of_week,      -- 1 = Thứ Hai
    case extract(isodow from date_day)::int
        when 1 then 'Thứ Hai' when 2 then 'Thứ Ba' when 3 then 'Thứ Tư' when 4 then 'Thứ Năm'
        when 5 then 'Thứ Sáu' when 6 then 'Thứ Bảy' else 'Chủ Nhật'
    end                                       as day_name,
    extract(isodow from date_day) in (6, 7)   as is_weekend,
    -- Quy ước chung: mùa khô tháng 11–4, mùa mưa tháng 5–10 (miền Trung lệch mùa, ghi chú trong docs)
    case when extract(month from date_day) in (11, 12, 1, 2, 3, 4) then 'Mùa khô' else 'Mùa mưa' end
                                              as season,
    case
        when to_char(date_day, 'MM-DD') = '01-01' then 'Tết Dương lịch'
        when to_char(date_day, 'MM-DD') = '04-30' then 'Ngày Giải phóng miền Nam'
        when to_char(date_day, 'MM-DD') = '05-01' then 'Quốc tế Lao động'
        when to_char(date_day, 'MM-DD') = '09-02' then 'Quốc khánh'
        when exists (select 1 from tet where date_day = tet_day) then 'Mùng 1 Tết'
    end                                       as holiday_name,
    exists (select 1 from tet where date_day between tet_day - 3 and tet_day + 4)
                                              as is_tet_period
from days
