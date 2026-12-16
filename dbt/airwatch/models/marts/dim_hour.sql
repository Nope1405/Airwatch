-- Giờ trong ngày theo giờ Việt Nam
select
    h as hour_of_day,
    case
        when h between 5 and 6   then 'Sáng sớm'
        when h between 7 and 8   then 'Cao điểm sáng'
        when h between 9 and 15  then 'Ban ngày'
        when h between 16 and 18 then 'Cao điểm chiều'
        when h between 19 and 21 then 'Tối'
        else 'Đêm'
    end as time_of_day
from generate_series(0, 23) as h
