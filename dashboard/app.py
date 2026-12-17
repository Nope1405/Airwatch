"""Dashboard AirWatch VN (Streamlit). Chỉ đọc schema marts trong airwatch_dwh.

Chạy từ gốc repo:  .\\.venv\\Scripts\\streamlit run dashboard\\app.py
Dữ liệu được cache 10 phút; pipeline cập nhật marts mỗi giờ.
"""

from __future__ import annotations

import sys
from pathlib import Path

import altair as alt
import pandas as pd
import pydeck as pdk
import streamlit as st
from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipelines.config import get_settings  # noqa: E402

st.set_page_config(page_title="AirWatch VN", page_icon="🌫️", layout="wide")

REGIONS = {"Bac": "Miền Bắc", "Trung": "Miền Trung", "Nam": "Miền Nam"}


@st.cache_resource
def engine():
    return create_engine(get_settings().dwh_url, pool_pre_ping=True)


@st.cache_data(ttl=600, show_spinner=False)
def query(sql: str, **params) -> pd.DataFrame:
    with engine().connect() as conn:
        return pd.read_sql(text(sql), conn, params=params)


def short_name(province_name: str) -> str:
    """Tên ngắn để vừa bảng và nhãn biểu đồ: 'Thành phố Hà Nội' -> 'Hà Nội'."""
    return province_name.removeprefix("Thành phố ")


def hex_to_rgb(color: str) -> list[int]:
    color = color.lstrip("#")
    return [int(color[i : i + 2], 16) for i in (0, 2, 4)]


# ---------------------------------------------------------------- dữ liệu
try:
    latest = query("select * from marts.mart_latest_aqi order by us_aqi desc")
except Exception as exc:  # noqa: BLE001
    st.error(
        "Không đọc được marts trong airwatch_dwh. Kiểm tra .env và đã chạy "
        "`python -m pipelines.run` (hoặc `.\\scripts\\dbt.ps1 build`) chưa.\n\n"
        f"Chi tiết: {exc}"
    )
    st.stop()

latest["region_name"] = latest["region"].map(REGIONS)
latest["short_name"] = latest["province_name"].map(short_name)
tz = get_settings().display_timezone

# ---------------------------------------------------------------- sidebar
st.sidebar.title("🌫️ AirWatch VN")
regions = st.sidebar.multiselect("Vùng", list(REGIONS.values()), default=list(REGIONS.values()))
provinces = latest[latest["region_name"].isin(regions)].sort_values("province_name")
default_province = "Thành phố Hà Nội" if "Thành phố Hà Nội" in set(provinces["province_name"]) \
    else provinces["province_name"].iloc[0]
province = st.sidebar.selectbox(
    "Tỉnh/thành xem chi tiết",
    provinces["province_name"],
    index=list(provinces["province_name"]).index(default_province),
)
location_id = provinces.loc[provinces["province_name"] == province, "location_id"].iloc[0]

newest = pd.to_datetime(latest["observed_at"]).max().tz_convert(tz)
st.sidebar.caption(f"Số liệu mới nhất: {newest:%H:%M %d/%m/%Y} (giờ Việt Nam)")
st.sidebar.caption(
    "Chỉ số US AQI. Mô hình CAMS Global độ phân giải ~45 km: là ước tính cho cả vùng, "
    "không phải số đo của trạm quan trắc."
)
st.sidebar.caption("Dữ liệu: [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0)")

view = latest[latest["region_name"].isin(regions)]

# ---------------------------------------------------------------- chỉ số chính
st.title("Chất lượng không khí Việt Nam")
c1, c2, c3, c4 = st.columns(4)
c1.metric("AQI trung bình", f"{view['us_aqi'].mean():.0f}",
          help="Trung bình AQI hiện tại của các tỉnh đang chọn")
worst = view.iloc[0]
c2.metric("Cao nhất", f"{worst['us_aqi']:.0f}", help=worst["province_name"])
c2.caption(worst["short_name"])
c3.metric("Tỉnh AQI > 100", int((view["us_aqi"] > 100).sum()),
          help="Từ mức 'Kém với nhóm nhạy cảm' trở lên")
c4.metric("Tỉnh mức Tốt", int((view["us_aqi"] <= 50).sum()), help="AQI từ 0 đến 50")

# ---------------------------------------------------------------- bản đồ + bảng hiện tại
left, right = st.columns([1, 1])
with left:
    st.subheader("Bản đồ AQI hiện tại")
    points = view.assign(
        color=view["color_hex"].map(hex_to_rgb),
        aqi_text=view["us_aqi"].round(0).astype(int).astype(str),
    )
    st.pydeck_chart(pdk.Deck(
        map_style=None,
        initial_view_state=pdk.ViewState(latitude=16.0, longitude=106.0, zoom=4.6),
        layers=[
            pdk.Layer("ScatterplotLayer", points, get_position=["longitude", "latitude"],
                      get_fill_color="color", get_radius=22000, opacity=0.8, stroked=True,
                      get_line_color=[60, 60, 60], line_width_min_pixels=1, pickable=True),
            pdk.Layer("TextLayer", points, get_position=["longitude", "latitude"],
                      get_text="aqi_text", get_size=12, get_color=[20, 20, 20]),
        ],
        tooltip={"text": "{province_name}\nAQI {aqi_text}: {category_name}\nPM2.5 {pm2_5} µg/m³"},
    ), height=560)

with right:
    st.subheader("Hiện tại theo tỉnh")
    st.dataframe(
        view[["short_name", "us_aqi", "pm2_5", "category_name"]].rename(columns={
            "short_name": "Tỉnh/thành", "us_aqi": "AQI", "category_name": "Mức",
            "pm2_5": "PM2.5",
        }),
        hide_index=True, height=560, width="stretch",
        column_config={
            "AQI": st.column_config.NumberColumn(format="%.0f", width="small"),
            "PM2.5": st.column_config.NumberColumn(format="%.0f", width="small"),
        },
    )

# ---------------------------------------------------------------- xếp hạng 7 ngày
st.subheader("Xếp hạng 7 ngày qua (AQI trung bình theo ngày)")
ranking = query("select * from marts.mart_province_ranking order by rank_7d")
ranking["Vùng"] = ranking["region"].map(REGIONS)
ranking["short_name"] = ranking["province_name"].map(short_name)
ranking = ranking[ranking["Vùng"].isin(regions)].dropna(subset=["avg_aqi_7d"])
# Số ngày đã qua thực sự có dữ liệu trong cửa sổ 7 ngày (chưa backfill thì ít hơn 7)
days_used = query("""
    select count(distinct date_day) as n
    from marts.mart_daily_aqi
    where date_day < (now() at time zone 'Asia/Ho_Chi_Minh')::date
      and date_day >= (now() at time zone 'Asia/Ho_Chi_Minh')::date - 7
""")["n"].iloc[0]
if ranking.empty:
    st.info("Chưa đủ dữ liệu các ngày đã qua. Chạy backfill để có lịch sử.")
else:
    if days_used < 7:
        st.caption(f"⚠️ Mới có {days_used} ngày dữ liệu trong 7 ngày qua (chưa backfill), "
                   "nên thứ hạng chỉ mang tính tạm thời.")
    chart = alt.Chart(ranking).mark_bar().encode(
        x=alt.X("avg_aqi_7d:Q", title="AQI trung bình 7 ngày"),
        # Mỗi tỉnh một hàng cao 20px, hiện đủ nhãn (không để Vega ẩn bớt nhãn chồng nhau)
        y=alt.Y("short_name:N", title=None,
                sort=alt.EncodingSortField(field="avg_aqi_7d", order="descending"),
                axis=alt.Axis(labelOverlap=False, labelLimit=160)),
        color=alt.Color("Vùng:N", scale=alt.Scale(domain=list(REGIONS.values()),
                                                 range=["#4c78a8", "#f58518", "#54a24b"])),
        tooltip=[alt.Tooltip("province_name", title="Tỉnh/thành"),
                 alt.Tooltip("rank_7d", title="Hạng"),
                 alt.Tooltip("avg_aqi_7d", title="AQI TB 7 ngày"),
                 alt.Tooltip("avg_aqi_30d", title="AQI TB 30 ngày"),
                 alt.Tooltip("hours_over_threshold_7d", title="Số giờ AQI > 100 (7 ngày)")],
    ).properties(height=alt.Step(20))
    st.altair_chart(chart, width="stretch")

# ---------------------------------------------------------------- chi tiết một tỉnh
st.header(province)
tab_forecast, tab_trend, tab_hour = st.tabs(
    ["48 giờ qua và dự báo 5 ngày", "Xu hướng theo tháng", "Giờ nào ô nhiễm nhất"]
)

with tab_forecast:
    hourly = query(
        """
        select observed_at, us_aqi, pm2_5, is_forecast
        from marts.fct_air_quality_hourly
        where location_id = :loc and observed_at >= now() - interval '48 hours'
          and us_aqi is not null
        order by observed_at
        """,
        loc=location_id,
    )
    hourly["Giờ"] = pd.to_datetime(hourly["observed_at"]).dt.tz_convert(tz).dt.tz_localize(None)
    hourly["Loại"] = hourly["is_forecast"].map({True: "Dự báo", False: "Đã qua"})
    base = alt.Chart(hourly).encode(
        x=alt.X("Giờ:T", title="Giờ Việt Nam", axis=alt.Axis(format="%Hh %d/%m", labelAngle=0))
    )
    st.altair_chart(
        base.mark_line(point=alt.OverlayMarkDef(size=12)).encode(
            y=alt.Y("us_aqi:Q", title="US AQI"),
            color=alt.Color("Loại:N", title=None,
                            scale=alt.Scale(domain=["Đã qua", "Dự báo"],
                                            range=["#4c78a8", "#f58518"])),
            tooltip=[alt.Tooltip("Giờ:T", format="%H:%M %d/%m"),
                     alt.Tooltip("us_aqi:Q", title="AQI", format=".0f"),
                     alt.Tooltip("pm2_5:Q", title="PM2.5"), "Loại:N"],
        )
        + alt.Chart(pd.DataFrame({"y": [50, 100, 150]})).mark_rule(
            color="#999", strokeDash=[2, 2]).encode(y="y:Q"),
        width="stretch",
    )

with tab_trend:
    monthly = query(
        """
        select date_trunc('month', date_day)::date as month,
               avg(avg_aqi) as avg_aqi, sum(hours_over_threshold) as hours_over
        from marts.mart_daily_aqi
        where location_id = :loc
        group by 1 order by 1
        """,
        loc=location_id,
    )
    if len(monthly) < 2:
        st.info("Cần dữ liệu nhiều tháng: chạy backfill không khí từ 2022-08-04.")
    st.altair_chart(
        alt.Chart(monthly).mark_line(point=True).encode(
            x=alt.X("month:T", title=None, axis=alt.Axis(format="%m/%Y")),
            y=alt.Y("avg_aqi:Q", title="AQI trung bình tháng"),
            tooltip=[alt.Tooltip("month:T", format="%m/%Y"), alt.Tooltip("avg_aqi:Q", format=".0f"),
                     alt.Tooltip("hours_over:Q", title="Số giờ AQI > 100")],
        ),
        width="stretch",
    )

with tab_hour:
    pattern = query(
        "select * from marts.mart_hourly_pattern where location_id = :loc order by hour_of_day",
        loc=location_id,
    )
    st.altair_chart(
        alt.Chart(pattern).mark_bar().encode(
            x=alt.X("hour_of_day:O", title="Giờ trong ngày (giờ Việt Nam)"),
            y=alt.Y("avg_aqi:Q", title="AQI trung bình"),
            color=alt.Color("time_of_day:N", title="Khung giờ"),
            tooltip=["hour_of_day", "time_of_day", "avg_aqi", "n_hours"],
        ),
        width="stretch",
    )

# ---------------------------------------------------------------- thời tiết
st.subheader("Thời tiết ảnh hưởng thế nào tới AQI")
impact = query("select * from marts.mart_weather_impact")
impact = impact[impact["region"].map(REGIONS).isin(regions)]
impact["Vùng"] = impact["region"].map(REGIONS)
st.altair_chart(
    alt.Chart(impact).mark_bar().encode(
        x=alt.X("rain_group:N", title=None, axis=alt.Axis(labels=False, ticks=False)),
        y=alt.Y("avg_aqi:Q", title="AQI trung bình"),
        color=alt.Color("rain_group:N", title="Mưa (giờ trước)",
                        scale=alt.Scale(domain=["Không mưa", "Có mưa"],
                                        range=["#f58518", "#4c78a8"])),
        column=alt.Column("wind_group:N", title=None),
        row=alt.Row("Vùng:N", title=None),
        tooltip=["Vùng", alt.Tooltip("rain_group", title="Mưa"),
                 alt.Tooltip("wind_group", title="Gió"),
                 alt.Tooltip("avg_aqi", title="AQI TB"), alt.Tooltip("n_hours", title="Số giờ")],
    ).properties(width=140, height=140),
)
st.caption("Mưa là tổng lượng mưa của giờ trước đó (≥ 0,1 mm tính là có mưa). "
           "Tương quan, không phải quan hệ nhân quả.")
