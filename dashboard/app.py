"""Dashboard AirWatch VN (Streamlit). Chỉ đọc schema marts trong airwatch_dwh.

Chạy từ gốc repo:  .\\.venv\\Scripts\\streamlit run dashboard\\app.py
Dữ liệu được cache 10 phút; pipeline cập nhật marts mỗi giờ.
Màu và chữ của khung giao diện nằm trong .streamlit/config.toml.

Nguyên tắc hình ảnh: khung giao diện trung tính, chỉ thang mức AQI mang màu.
Mọi biểu đồ AQI dùng chung dải 6 mức màu làm nền; dữ liệu vẽ bằng màu mực.
"""

from __future__ import annotations

import base64
import io
import json
import math
import sys
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import pydeck as pdk
import streamlit as st
from matplotlib.path import Path as GeoPath
from PIL import Image
from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipelines.config import get_settings  # noqa: E402

st.set_page_config(page_title="AirWatch VN", page_icon="🌫️", layout="wide")

REGIONS = {"Bac": "Miền Bắc", "Trung": "Miền Trung", "Nam": "Miền Nam"}
WEEKDAYS = ["thứ Hai", "thứ Ba", "thứ Tư", "thứ Năm", "thứ Sáu", "thứ Bảy", "Chủ nhật"]

# Bảng màu khung giao diện (trùng .streamlit/config.toml)
INK = "#18303D"      # mực: chữ, dữ liệu
MUTED = "#5B6B73"    # khói: chữ phụ, trục
RIVER = "#1F6F8B"    # sông: phần tử đang chọn
RULE = "#C9D3D7"     # đường kẻ, lưới
FONT = "Be Vietnam Pro"
BAND_OPACITY = 0.28  # độ đậm dải mức AQI phía sau biểu đồ


@alt.theme.register("airwatch", enable=True)
def airwatch_theme() -> alt.theme.ThemeConfig:
    axis = {"labelColor": MUTED, "titleColor": MUTED, "gridColor": RULE, "domainColor": RULE,
            "tickColor": RULE, "grid": False, "labelFontSize": 12, "titleFontSize": 12,
            "titleFontWeight": 500,
            "labelFont": FONT, "titleFont": FONT}
    return {"config": {
        "font": FONT, "background": "transparent", "view": {"stroke": None},
        "axis": axis,
        "legend": {"labelColor": INK, "titleColor": MUTED, "labelFontSize": 12,
                   "titleFontSize": 12, "titleFontWeight": 500, "orient": "top",
                   "labelFont": FONT, "titleFont": FONT},
        "header": {"labelColor": INK, "labelFontSize": 12, "labelFont": FONT,
                   "titleFont": FONT},
        "text": {"font": FONT, "color": INK},
    }}


# Chữ: một họ Be Vietnam Pro; thang cỡ 13 / 16 / 18 / 28 / 40 px
st.html(f"""
<style>
  .aw-headline {{ font-size: 2.5rem; font-weight: 700; line-height: 1.12;
                  letter-spacing: -0.015em; color: {INK}; margin: 0 0 .5rem; }}
  .aw-nowrap {{ white-space: nowrap; }}
  @media (max-width: 640px) {{
    .aw-headline {{ font-size: 1.875rem; }}
    .aw-nowrap {{ white-space: normal; }}
    .aw-lede {{ font-size: 1rem; }}
  }}
  .aw-lede {{ font-size: 1.125rem; line-height: 1.55; color: {INK}; max-width: 62ch;
              margin: 0 0 .25rem; }}
  .aw-note {{ font-size: .8125rem; line-height: 1.5; color: {MUTED}; max-width: 70ch; margin: 0; }}
  .aw-place {{ font-size: 1.75rem; font-weight: 700; color: {INK}; margin: 0 0 .35rem;
               letter-spacing: -0.01em; }}
  .aw-chip {{ display: inline-block; padding: .1em .5em; border-radius: 3px; font-weight: 600;
              border: 1px solid rgba(24,48,61,.35); color: {INK}; margin-right: .4em; }}
  .aw-chip.dark {{ color: #fff; }}
  .aw-legend {{ max-width: 360px; }}
  .aw-ramp {{ height: 10px; border-radius: 2px; border: 1px solid {RULE}; }}
  .aw-ticks {{ display: flex; justify-content: space-between; font-size: .75rem; color: {MUTED};
               margin: 2px 0 6px; }}
  .aw-advice {{ font-size: 1rem; line-height: 1.55; color: {INK}; max-width: 64ch; margin: 0; }}
</style>
""")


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


def is_dark(color: str) -> bool:
    r, g, b = hex_to_rgb(color)
    return 0.299 * r + 0.587 * g + 0.114 * b < 140


def chip(aqi: float, category: str, color: str) -> str:
    cls = "aw-chip dark" if is_dark(color) else "aw-chip"
    return f'<span class="{cls}" style="background:{color}">AQI {aqi:.0f} {category}</span>'


def nice_max(value: float, floor: int) -> int:
    return max(floor, int(math.ceil(value / 50.0)) * 50)


# Thang màu nhiệt độ cố định 10–35 °C để màu không đổi nghĩa giữa các giờ
TEMP_STOPS = [(10, "#2B6CB0"), (17, "#8FC1DC"), (23, "#F3E3A6"), (29, "#F08A4B"), (35, "#B83227")]


def temp_rgb(t: float) -> list[int]:
    t = min(max(t, TEMP_STOPS[0][0]), TEMP_STOPS[-1][0])
    for (t0, c0), (t1, c1) in zip(TEMP_STOPS, TEMP_STOPS[1:], strict=False):
        if t <= t1:
            f = (t - t0) / (t1 - t0)
            a, b = hex_to_rgb(c0), hex_to_rgb(c1)
            return [round(x + (y - x) * f) for x, y in zip(a, b, strict=True)]
    return hex_to_rgb(TEMP_STOPS[-1][1])


BOUNDARY_FILE = Path(__file__).parent / "data" / "vn_boundary.geojson"
# Bản đồ nền Carto Positron không nhãn: bản có nhãn ghi tên biển và địa danh bằng tiếng nước
# ngoài. Nhãn địa lý do dashboard tự vẽ bằng tiếng Việt (MAP_LABELS).
BASEMAP = "https://basemaps.cartocdn.com/gl/positron-nolabels-gl-style/style.json"
# Hoàng Sa, Trường Sa: file ranh giới geoBoundaries không có polygon hai quần đảo này
MAP_LABELS = pd.DataFrame([
    ("Biển Đông", 13.2, 111.3, 14),
    ("Quần đảo Hoàng Sa (Việt Nam)", 16.5, 112.0, 11),
    ("Quần đảo Trường Sa (Việt Nam)", 10.0, 114.2, 11),
    ("Vịnh Bắc Bộ", 20.0, 107.9, 11),
    ("Vịnh Thái Lan", 9.6, 102.3, 11),
    ("TRUNG QUỐC", 23.9, 106.0, 11),
    ("LÀO", 19.6, 102.9, 11),
    ("THÁI LAN", 15.6, 101.0, 11),
    ("CAMPUCHIA", 12.7, 104.9, 11),
], columns=["name", "latitude", "longitude", "size"])


@st.cache_resource
def vn_boundary() -> tuple[dict, list[GeoPath]]:
    """Ranh giới Việt Nam (geoBoundaries ADM0, CC BY 4.0): GeoJSON để vẽ viền, Path để cắt ảnh."""
    geojson = json.loads(BOUNDARY_FILE.read_text(encoding="utf-8"))
    paths = []
    for feature in geojson["features"]:
        geom = feature["geometry"]
        polygons = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        paths += [GeoPath(poly[0]) for poly in polygons]  # vòng ngoài; không có lỗ
    return geojson, paths


def _mercator_y(lat: np.ndarray) -> np.ndarray:
    return np.log(np.tan(np.pi / 4 + np.radians(lat) / 2))


@st.cache_data(show_spinner=False)
def temperature_image(lats: tuple, lons: tuple, temps: tuple,
                      width: int = 420) -> tuple[str, list[float]]:
    """Ảnh nhiệt độ nội suy (IDW) phủ kín lãnh thổ, trong suốt ngoài ranh giới.

    Các hàng ảnh cách đều theo toạ độ Mercator (như bản đồ nền), nên mép ảnh khớp đường
    biên khi trải lên bản đồ. Trả về (data URL PNG, bounds [tây, nam, đông, bắc]).
    """
    _, paths = vn_boundary()
    west, east, south, north = 102.0, 109.6, 8.3, 23.5
    y_top, y_bottom = _mercator_y(np.array([north, south]))
    height = int(width * (y_top - y_bottom) / np.radians(east - west))
    lon_axis = np.linspace(west, east, width)
    lat_axis = np.degrees(2 * np.arctan(np.exp(np.linspace(y_top, y_bottom, height))) - np.pi / 2)
    glon, glat = np.meshgrid(lon_axis, lat_axis)
    pts = np.column_stack([glon.ravel(), glat.ravel()])
    inside = np.zeros(len(pts), dtype=bool)
    for path in paths:
        (x0, y0), (x1, y1) = path.vertices.min(axis=0), path.vertices.max(axis=0)
        box = (pts[:, 0] >= x0) & (pts[:, 0] <= x1) & (pts[:, 1] >= y0) & (pts[:, 1] <= y1)
        if box.any():
            inside[box] |= path.contains_points(pts[box])

    lat, lon, temp = np.array(lats), np.array(lons), np.array(temps)
    p = pts[inside]
    dy = (p[:, 1:2] - lat[None, :]) * 111.0
    dx = (p[:, 0:1] - lon[None, :]) * 111.0 * np.cos(np.radians(p[:, 1:2]))
    w = 1.0 / np.maximum(np.hypot(dx, dy), 1.0) ** 2.5
    value = (w * temp[None, :]).sum(axis=1) / w.sum(axis=1)

    # Bảng màu 10–35 °C, mỗi 0,1 độ một màu
    lut_t = np.arange(10.0, 35.01, 0.1)
    lut = np.array([temp_rgb(t) for t in lut_t], dtype=np.uint8)
    idx = np.clip(np.round((value - 10.0) / 0.1).astype(int), 0, len(lut) - 1)
    rgba = np.zeros((len(pts), 4), dtype=np.uint8)
    rgba[inside, :3] = lut[idx]
    rgba[inside, 3] = 205
    buf = io.BytesIO()
    Image.fromarray(rgba.reshape(height, width, 4), "RGBA").save(buf, format="PNG")
    url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    return url, [west, south, east, north]


# ---------------------------------------------------------------- dữ liệu
try:
    latest = query("select * from marts.mart_latest_aqi order by us_aqi desc")
    categories = query("select * from marts.dim_aqi_category order by aqi_category_key")
except Exception as exc:  # noqa: BLE001
    st.error(
        "Không đọc được dữ liệu từ kho airwatch_dwh. Kiểm tra mật khẩu trong .env, rồi chạy "
        "`python -m pipelines.run` để nạp dữ liệu.\n\n"
        f"Chi tiết: {exc}"
    )
    st.stop()

latest["region_name"] = latest["region"].map(REGIONS)
latest["short_name"] = latest["province_name"].map(short_name)
tz = get_settings().display_timezone
CAT_COLORS = dict(zip(categories["category_name"], categories["color_hex"], strict=True))


def aqi_scale(channel: str, field: str, cap: int, title: str,
              values: list[int] | None = None) -> alt.X | alt.Y:
    """Mã hoá trục AQI dùng chung cho mọi lớp của một biểu đồ.

    Vega-Lite gộp trục các lớp: chỉ cần một lớp ghi axis=None hay tiêu đề khác là trục biến
    mất hoặc lỗi, nên các lớp phải khai báo trục giống hệt nhau.
    """
    cls = alt.X if channel == "x" else alt.Y
    return cls(field, title=title, scale=alt.Scale(domain=[0, cap], nice=False),
               axis=alt.Axis(values=values) if values else alt.Axis())


def bands(channel: str, cap: int, title: str, values: list[int] | None = None) -> alt.Chart:
    """Dải 6 mức AQI làm nền biểu đồ, theo trục x hoặc y, cắt ở `cap`."""
    lo = [0] + categories["max_aqi"].tolist()[:-1]
    data = categories.assign(lo=lo, hi=categories["max_aqi"].clip(upper=cap))
    data = data[data["lo"] < cap]
    enc = {channel: aqi_scale(channel, "lo:Q", cap, title, values),
           f"{channel}2": "hi:Q",
           "color": alt.Color("color_hex:N", scale=None)}
    # tooltip=False: Streamlit bật tooltip mặc định cho mọi lớp; dải nền không cần
    return alt.Chart(data).mark_rect(opacity=BAND_OPACITY, tooltip=False).encode(**enc)


# ---------------------------------------------------------------- sidebar
st.sidebar.markdown("### AirWatch VN")
regions = st.sidebar.multiselect("Vùng", list(REGIONS.values()), default=list(REGIONS.values()))
if not regions:
    st.sidebar.warning("Chọn ít nhất một vùng để xem số liệu.")
    st.stop()
provinces = latest[latest["region_name"].isin(regions)].sort_values("province_name")
default_province = "Thành phố Hà Nội" if "Thành phố Hà Nội" in set(provinces["province_name"]) \
    else provinces["province_name"].iloc[0]
province = st.sidebar.selectbox(
    "Tỉnh/thành xem chi tiết",
    provinces["province_name"],
    index=list(provinces["province_name"]).index(default_province),
)
location_id = provinces.loc[provinces["province_name"] == province, "location_id"].iloc[0]
st.sidebar.caption(
    "Chỉ số US AQI từ mô hình CAMS Global, độ phân giải khoảng 45 km: là ước tính cho cả vùng, "
    "không phải số đo của trạm quan trắc."
)
st.sidebar.caption("Dữ liệu: [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0)")

view = latest[latest["region_name"].isin(regions)]
newest = pd.to_datetime(latest["observed_at"]).max().tz_convert(tz)

# ---------------------------------------------------------------- mở đầu: một câu + thang AQI
counts = view["category_name"].value_counts()
parts = [f"{counts[c]} ở mức {c}" for c in categories["category_name"] if c in counts]
over = int((view["us_aqi"] > 100).sum())
worst = view.iloc[0]
scope = "34 tỉnh thành" if len(view) == len(latest) else f"{len(view)} tỉnh thành đang chọn"
over_text = "chưa nơi nào vượt ngưỡng 100" if over == 0 else f"{over} nơi vượt ngưỡng 100"
st.html(
    f'<h1 class="aw-headline">Không khí Việt Nam <span class="aw-nowrap">lúc {newest:%H:%M}, '
    f'{WEEKDAYS[newest.weekday()]} {newest:%d/%m}</span></h1>'
    f'<p class="aw-lede">Trong {scope}: {", ".join(parts)}; {over_text}. '
    f'Cao nhất là {worst["short_name"]} với AQI {worst["us_aqi"]:.0f}.</p>'
)

cap = nice_max(view["us_aqi"].max() + 10, 200)
ladder = view.assign(
    bin=(view["us_aqi"] // 4) * 4 + 2,
    selected=view["province_name"] == province,
).sort_values("us_aqi")
ladder["stack"] = ladder.groupby("bin").cumcount() + 1
band_names = categories.assign(lo=[0] + categories["max_aqi"].tolist()[:-1])
band_names = band_names[band_names["lo"] < cap].assign(
    mid=lambda d: (d["lo"] + d["max_aqi"].clip(upper=cap)) / 2)
LADDER_TICKS = [0, 50, 100, 150, 200, 300]
y_top = max(6, int(ladder["stack"].max()) + 3)
dots = alt.Chart(ladder).mark_circle(stroke=INK, opacity=1).encode(
    x=aqi_scale("x", "bin:Q", cap, "US AQI", LADDER_TICKS),
    y=alt.Y("stack:Q", scale=alt.Scale(domain=[0, y_top]), axis=None),
    color=alt.Color("color_hex:N", scale=None),
    size=alt.condition("datum.selected", alt.value(340), alt.value(150)),
    strokeWidth=alt.condition("datum.selected", alt.value(3), alt.value(1)),
    tooltip=[alt.Tooltip("province_name", title="Tỉnh/thành"),
             alt.Tooltip("us_aqi", title="AQI", format=".0f"),
             alt.Tooltip("category_name", title="Mức"),
             alt.Tooltip("pm2_5", title="PM2.5 (µg/m³)", format=".1f")],
)
# Tên tỉnh đang xem đặt trên đỉnh cột chấm của nó, nối xuống chấm bằng một vạch mảnh
column_top = ladder.groupby("bin")["stack"].max()
picked = ladder[ladder["selected"]].assign(label_y=lambda d: d["bin"].map(column_top) + 1.3)
label_x = aqi_scale("x", "bin:Q", cap, "US AQI", LADDER_TICKS)
callout_rule = alt.Chart(picked).mark_rule(color=INK, strokeWidth=1, tooltip=False).encode(
    x=label_x, y=alt.Y("stack:Q", scale=alt.Scale(domain=[0, y_top]), axis=None),
    y2="label_y:Q")
callout_text = alt.Chart(picked).mark_text(
    baseline="bottom", dy=-2, fontSize=13, fontWeight=600, color=INK, tooltip=False).encode(
    x=label_x, y=alt.Y("label_y:Q", scale=alt.Scale(domain=[0, y_top]), axis=None),
    text="short_name:N")
# Tên mức tự cắt theo bề rộng dải (mỗi dải rộng 50 AQI) để không đè nhau trên màn hẹp
names = alt.Chart(band_names).mark_text(
    baseline="top", dy=6, fontSize=11, color=MUTED, tooltip=False,
    limit=alt.expr(f"width * 50 / {cap} - 8")).encode(
    x=aqi_scale("x", "mid:Q", cap, "US AQI", LADDER_TICKS), y=alt.value(0),
    text="category_name:N")
st.altair_chart(
    alt.layer(bands("x", cap, "US AQI", LADDER_TICKS),
              names, callout_rule, callout_text, dots).properties(height=210),
    width="stretch", theme=None,
)
st.html('<p class="aw-note">Mỗi chấm là một tỉnh thành, đặt theo AQI hiện tại; '
        'chấm viền đậm là tỉnh đang xem chi tiết. Rê chuột hoặc chạm vào chấm để xem tên.</p>')

# ---------------------------------------------------------------- bản đồ + bảng hiện tại
left, right = st.columns([1, 1], gap="large")
with left:
    st.subheader("Trên bản đồ")
    layer_choice = st.segmented_control(
        "Tô màu bản đồ theo", ["AQI", "Nhiệt độ"], default="AQI",
        label_visibility="collapsed",
    ) or "AQI"
    view_state = pdk.ViewState(latitude=16.0, longitude=106.0, zoom=4.6)
    if layer_choice == "AQI":
        points = view.assign(
            color=view["color_hex"].map(hex_to_rgb),
            label=view["us_aqi"].round(0).astype(int).astype(str),
        )
        layers = [
            pdk.Layer("ScatterplotLayer", points, get_position=["longitude", "latitude"],
                      get_fill_color="color", get_radius=22000, opacity=0.9, stroked=True,
                      get_line_color=hex_to_rgb(INK), line_width_min_pixels=1, pickable=True),
        ]
        tooltip = {"text": "{province_name}\nAQI {label}: {category_name}\nPM2.5 {pm2_5} µg/m³"}
        legend = ""
    else:
        weather = query("""
            select distinct on (location_id) location_id, observed_at, temperature, humidity,
                   wind_speed
            from marts.fct_weather_hourly
            where observed_at <= now() and temperature is not null
            order by location_id, observed_at desc
        """)
        points = view.merge(weather, on="location_id", suffixes=("", "_w"))
        points = points.assign(
            color=points["temperature"].map(temp_rgb),
            label=points["temperature"].round(0).astype(int).astype(str),
        )
        image, bounds = temperature_image(tuple(points["latitude"]), tuple(points["longitude"]),
                                          tuple(points["temperature"]))
        layers = [
            # String: để deck.gl coi data URL là chuỗi, không phải biểu thức
            pdk.Layer("BitmapLayer", data=None, image=pdk.types.String(image), bounds=bounds,
                      pickable=False),
            pdk.Layer("GeoJsonLayer", vn_boundary()[0], stroked=True, filled=False,
                      get_line_color=hex_to_rgb(INK), line_width_min_pixels=1),
            pdk.Layer("ScatterplotLayer", points, get_position=["longitude", "latitude"],
                      get_fill_color="color", get_radius=17000, opacity=1, stroked=True,
                      get_line_color=hex_to_rgb(INK), line_width_min_pixels=1, pickable=True),
        ]
        tooltip = {"text": "{province_name}\nNhiệt độ {temperature} °C\n"
                           "Độ ẩm {humidity}%\nGió {wind_speed} km/h"}
        hour = pd.to_datetime(points["observed_at_w"]).max().tz_convert(tz)
        gradient = ", ".join(f"{c} {(t - 10) / 25 * 100:.0f}%" for t, c in TEMP_STOPS)
        ticks = "".join(f"<span>{t}°</span>" for t in range(10, 36, 5))
        legend = (
            f'<div class="aw-legend"><div class="aw-ramp" style="background:'
            f'linear-gradient(90deg, {gradient})"></div><div class="aw-ticks">{ticks}</div>'
            f'<p class="aw-note">Nhiệt độ lúc {hour:%H:%M} giờ Việt Nam. Màu giữa các tỉnh '
            "được nội suy từ 34 điểm, chỉ để thấy xu hướng; số chính xác ở từng chấm. "
            "Ranh giới: geoBoundaries (CC BY 4.0).</p></div>"
        )
    layers.append(pdk.Layer("TextLayer", MAP_LABELS, get_position=["longitude", "latitude"],
                            get_text="name", get_size="size", get_color=hex_to_rgb(MUTED),
                            get_text_anchor=pdk.types.String("middle"),
                            character_set=pdk.types.String("auto"),  # chữ có dấu tiếng Việt
                            font_family=pdk.types.String(FONT)))
    layers.append(pdk.Layer("TextLayer", points, get_position=["longitude", "latitude"],
                            get_text="label", get_size=12, get_color=hex_to_rgb(INK)))
    st.pydeck_chart(pdk.Deck(map_style=BASEMAP, initial_view_state=view_state,
                             layers=layers, tooltip=tooltip), height=500)
    if legend:
        st.html(legend)

with right:
    st.subheader("Từng tỉnh thành")
    table = view[["short_name", "us_aqi", "pm2_5", "category_name"]].rename(columns={
        "short_name": "Tỉnh/thành", "us_aqi": "AQI", "category_name": "Mức", "pm2_5": "PM2.5",
    })
    styled = table.style.map(
        lambda c: f"background-color: {CAT_COLORS.get(c, '#ffffff')}55", subset=["Mức"]
    ).format({"AQI": "{:.0f}", "PM2.5": "{:.0f}"})
    st.dataframe(
        styled, hide_index=True, height=540, width="stretch",
        column_config={
            "AQI": st.column_config.NumberColumn(width="small"),
            "PM2.5": st.column_config.NumberColumn(width="small", help="Bụi mịn PM2.5, µg/m³"),
        },
    )

# ---------------------------------------------------------------- chi tiết một tỉnh
current = latest[latest["province_name"] == province].iloc[0]
badge = chip(current["us_aqi"], current["category_name"], current["color_hex"])
st.html(
    f'<h2 class="aw-place">{current["short_name"]}</h2>'
    f'<p class="aw-advice">{badge}{current["advice"]}</p>'
)
tab_forecast, tab_trend, tab_hour = st.tabs(
    ["48 giờ qua và 5 ngày tới", "Theo tháng", "Theo giờ trong ngày"]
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
    y_cap = nice_max(hourly["us_aqi"].max() + 10, 150) if len(hourly) else 150
    line = alt.Chart(hourly).mark_line(color=INK, strokeWidth=2).encode(
        x=alt.X("Giờ:T", title="Giờ Việt Nam", axis=alt.Axis(format="%Hh %d/%m", labelAngle=0)),
        y=aqi_scale("y", "us_aqi:Q", y_cap, "US AQI"),
        strokeDash=alt.StrokeDash("Loại:N", title=None,
                                  scale=alt.Scale(domain=["Đã qua", "Dự báo"],
                                                  range=[[1, 0], [5, 4]])),
        tooltip=[alt.Tooltip("Giờ:T", format="%H:%M %d/%m"),
                 alt.Tooltip("us_aqi:Q", title="AQI", format=".0f"),
                 alt.Tooltip("pm2_5:Q", title="PM2.5", format=".1f"), "Loại:N"],
    )
    st.altair_chart((bands("y", y_cap, "US AQI") + line).properties(height=320),
                    width="stretch", theme=None)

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
        st.info("Mới có dữ liệu một tháng. Chạy backfill từ 04/08/2022 để xem xu hướng nhiều năm.")
    y_cap = nice_max(monthly["avg_aqi"].max() + 10, 150) if len(monthly) else 150
    trend = alt.Chart(monthly).mark_line(color=INK, strokeWidth=2,
                                         point=alt.OverlayMarkDef(color=INK, size=40)).encode(
        x=alt.X("month:T", title=None, axis=alt.Axis(format="%m/%Y")),
        y=aqi_scale("y", "avg_aqi:Q", y_cap, "AQI trung bình tháng"),
        tooltip=[alt.Tooltip("month:T", title="Tháng", format="%m/%Y"),
                 alt.Tooltip("avg_aqi:Q", title="AQI trung bình", format=".0f"),
                 alt.Tooltip("hours_over:Q", title="Số giờ AQI > 100")],
    )
    st.altair_chart((bands("y", y_cap, "AQI trung bình tháng") + trend).properties(height=320),
                    width="stretch", theme=None)

with tab_hour:
    pattern = query(
        "select * from marts.mart_hourly_pattern where location_id = :loc order by hour_of_day",
        loc=location_id,
    )
    y_cap = nice_max(pattern["avg_aqi"].max() + 10, 150) if len(pattern) else 150
    bars = alt.Chart(pattern).mark_bar(color=INK, opacity=0.85).encode(
        x=alt.X("hour_of_day:O", title="Giờ trong ngày (giờ Việt Nam)",
                axis=alt.Axis(labelAngle=0)),
        y=aqi_scale("y", "avg_aqi:Q", y_cap, "AQI trung bình"),
        tooltip=[alt.Tooltip("hour_of_day", title="Giờ"),
                 alt.Tooltip("time_of_day", title="Khung giờ"),
                 alt.Tooltip("avg_aqi", title="AQI trung bình", format=".0f"),
                 alt.Tooltip("n_hours", title="Số giờ dữ liệu")],
    )
    st.altair_chart((bands("y", y_cap, "AQI trung bình") + bars).properties(height=320),
                    width="stretch", theme=None)

# ---------------------------------------------------------------- xếp hạng 7 ngày
st.subheader("Xếp hạng 7 ngày qua")
ranking = query("select * from marts.mart_province_ranking order by rank_7d")
ranking["Vùng"] = ranking["region"].map(REGIONS)
ranking["short_name"] = ranking["province_name"].map(short_name)
ranking["selected"] = ranking["province_name"] == province
ranking = ranking[ranking["Vùng"].isin(regions)].dropna(subset=["avg_aqi_7d"])
# Số ngày đã qua thực sự có dữ liệu trong cửa sổ 7 ngày (chưa backfill thì ít hơn 7)
days_used = query("""
    select count(distinct date_day) as n
    from marts.mart_daily_aqi
    where date_day < (now() at time zone 'Asia/Ho_Chi_Minh')::date
      and date_day >= (now() at time zone 'Asia/Ho_Chi_Minh')::date - 7
""")["n"].iloc[0]
if ranking.empty:
    st.info("Chưa có ngày nào trọn vẹn để xếp hạng. Chạy backfill để có lịch sử.")
else:
    note = "AQI trung bình theo ngày của mỗi tỉnh; tỉnh đang xem tô màu xanh."
    if days_used < 7:
        note += (f" Hiện mới có {days_used} ngày dữ liệu (chưa backfill), "
                 "nên thứ hạng còn tạm thời.")
    st.html(f'<p class="aw-note">{note}</p>')
    r_cap = nice_max(ranking["avg_aqi_7d"].max() + 5, 100)
    r_ticks = list(range(0, r_cap + 1, 25))
    rank_bars = alt.Chart(ranking).mark_bar(height=10).encode(
        x=aqi_scale("x", "avg_aqi_7d:Q", r_cap, "AQI trung bình 7 ngày", r_ticks),
        y=alt.Y("short_name:N", title=None,
                sort=alt.EncodingSortField(field="avg_aqi_7d", order="descending"),
                axis=alt.Axis(labelOverlap=False, labelLimit=160, labelColor=INK,
                              ticks=False, domain=False)),
        color=alt.condition("datum.selected", alt.value(RIVER), alt.value(INK)),
        tooltip=[alt.Tooltip("province_name", title="Tỉnh/thành"),
                 alt.Tooltip("Vùng"),
                 alt.Tooltip("rank_7d", title="Hạng"),
                 alt.Tooltip("avg_aqi_7d", title="AQI trung bình 7 ngày", format=".0f"),
                 alt.Tooltip("avg_aqi_30d", title="AQI trung bình 30 ngày", format=".0f"),
                 alt.Tooltip("hours_over_threshold_7d", title="Số giờ AQI > 100 (7 ngày)")],
    )
    st.altair_chart(
        (bands("x", r_cap, "AQI trung bình 7 ngày", r_ticks) + rank_bars)
        .properties(height=alt.Step(20)),
        width="stretch", theme=None,
    )

# ---------------------------------------------------------------- thời tiết
st.subheader("Mưa và gió ảnh hưởng thế nào")
impact = query("select * from marts.mart_weather_impact")
impact["Vùng"] = impact["region"].map(REGIONS)
impact = impact[impact["Vùng"].isin(regions)]
impact["Gió"] = impact["wind_group"].str.replace(r"^\d+\.\s*", "", regex=True)
impact["wind_order"] = impact["wind_group"].str.extract(r"^(\d+)", expand=False).astype(int)
# Mỗi vùng một biểu đồ cột nhóm co giãn theo bề ngang (biểu đồ lưới có bề rộng cố định,
# tràn ngang trên màn hẹp)
wind_order = (impact.drop_duplicates("Gió").sort_values("wind_order")["Gió"].tolist())
y_max = float(impact["avg_aqi"].max()) * 1.1 if len(impact) else 100
for i, region_name in enumerate([r for r in REGIONS.values() if r in regions]):
    part = impact[impact["Vùng"] == region_name]
    if part.empty:
        continue
    st.altair_chart(
        alt.Chart(part, title=alt.Title(region_name, anchor="start", fontSize=13,
                                        color=INK, fontWeight=600)).mark_bar().encode(
            x=alt.X("Gió:N", title=None, sort=wind_order, axis=alt.Axis(labelAngle=0)),
            xOffset=alt.XOffset("rain_group:N", sort=["Không mưa", "Có mưa"]),
            y=alt.Y("avg_aqi:Q", title="AQI trung bình", scale=alt.Scale(domain=[0, y_max])),
            color=alt.Color("rain_group:N", title="Mưa trong giờ trước",
                            scale=alt.Scale(domain=["Không mưa", "Có mưa"],
                                            range=["#A7B4BA", INK]),
                            legend=alt.Legend() if i == 0 else None),  # chú thích một lần
            tooltip=["Vùng", alt.Tooltip("rain_group", title="Mưa"),
                     alt.Tooltip("Gió", title="Gió"),
                     alt.Tooltip("avg_aqi", title="AQI trung bình", format=".0f"),
                     alt.Tooltip("n_hours", title="Số giờ")],
        ).properties(height=170),
        width="stretch", theme=None,
    )
st.html('<p class="aw-note">Có mưa nghĩa là giờ trước đó mưa từ 0,1 mm. Đây là tương quan '
        "trong dữ liệu, không chứng minh mưa hay gió làm AQI giảm.</p>")
st.html(f'<p class="aw-note">Cập nhật lần cuối {newest:%H:%M %d/%m/%Y} giờ Việt Nam. '
        "Dữ liệu tự làm mới mỗi giờ.</p>")
