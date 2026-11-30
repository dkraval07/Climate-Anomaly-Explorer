import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import pydeck as pdk
import requests
import streamlit as st

st.set_page_config(
    page_title="Climate & Anomaly Explorer",
    page_icon="🌡️",
    layout="wide",
)

DEFAULT_CITIES = {
    "Surat, India": {"lat": 21.1702, "lon": 72.8311, "tz": "Asia/Kolkata"},
    "Mumbai, India": {"lat": 19.0760, "lon": 72.8777, "tz": "Asia/Kolkata"},
    "New Delhi, India": {"lat": 28.6139, "lon": 77.2090, "tz": "Asia/Kolkata"},
    "Bengaluru, India": {"lat": 12.9716, "lon": 77.5946, "tz": "Asia/Kolkata"},
    "London, United Kingdom": {"lat": 51.5085, "lon": -0.1257, "tz": "Europe/London"},
    "Tokyo, Japan": {"lat": 35.6895, "lon": 139.6917, "tz": "Asia/Tokyo"},
    "New York, United States": {"lat": 40.7143, "lon": -74.0060, "tz": "America/New_York"},
}

if "cities" not in st.session_state:
    st.session_state.cities = DEFAULT_CITIES.copy()


@st.cache_data(ttl=86400)
def search_city(query: str) -> list[dict]:
    """Query Open-Meteo Geocoding API for matching cities."""
    url = "https://geocoding-api.open-meteo.com/v1/search"
    params = {"name": query, "count": 5, "language": "en", "format": "json"}
    resp = requests.get(url, params=params, timeout=15)
    resp.raise_for_status()
    return resp.json().get("results", [])


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_historical_daily(
    lat: float, lon: float, timezone: str, start_date: str, end_date: str
) -> pd.DataFrame:
    """Fetch daily mean temperature and precipitation from Open-Meteo Archive API."""
    url = "https://archive-api.open-meteo.com/v1/archive"
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start_date,
        "end_date": end_date,
        "daily": "temperature_2m_mean,temperature_2m_max,precipitation_sum",
        "timezone": timezone or "auto",
    }
    response = requests.get(url, params=params, timeout=30)
    response.raise_for_status()
    daily = response.json().get("daily", {})

    df = pd.DataFrame(
        {
            "date": pd.to_datetime(daily["time"]),
            "temp_mean": daily["temperature_2m_mean"],
            "temp_max": daily["temperature_2m_max"],
            "precip_sum": daily["precipitation_sum"],
        }
    )
    df["year"] = df["date"].dt.year
    df["month"] = df["date"].dt.month
    df["month_name"] = df["date"].dt.strftime("%b")
    return df


def compute_monthly_anomalies(
    df: pd.DataFrame, metric: str, baseline_start: int, baseline_end: int
) -> pd.DataFrame:
    """Aggregate daily data to monthly and calculate anomalies vs. baseline period."""
    col = "temp_mean" if "Temperature" in metric else "precip_sum"
    agg_func = "mean" if "Temperature" in metric else "sum"

    monthly = (
        df.groupby(["year", "month", "month_name"], as_index=False)[col]
        .agg(agg_func)
        .rename(columns={col: "value"})
    )
    baseline = (
        monthly[(monthly["year"] >= baseline_start) & (monthly["year"] <= baseline_end)]
        .groupby("month", as_index=False)["value"]
        .mean()
        .rename(columns={"value": "baseline"})
    )
    merged = monthly.merge(baseline, on="month", how="left")
    merged["anomaly"] = merged["value"] - merged["baseline"]
    merged["year_month"] = pd.to_datetime(
        merged["year"].astype(str) + "-" + merged["month"].astype(str).str.zfill(2) + "-01"
    )
    return merged.sort_values("year_month").reset_index(drop=True)


def anomaly_to_rgba(anomaly: float, is_temp: bool) -> list[int]:
    """Map positive/negative anomalies to a diverging red-blue RGBA color."""
    scale = 2.0 if is_temp else 50.0
    norm = max(-1.0, min(1.0, anomaly / scale))
    if norm >= 0:
        return [220, int(220 * (1 - norm)), int(180 * (1 - norm)), 210]
    norm = abs(norm)
    return [int(180 * (1 - norm)), int(210 * (1 - norm)), 230, 210]


# --- Sidebar Controls ---
st.sidebar.title("Explorer Controls")

with st.sidebar.expander("🔍 Search & Add City", expanded=True):
    search_query = st.text_input("City name", placeholder="e.g., Reykjavik, Cairo, Sydney")
    if search_query.strip():
        try:
            matches = search_city(search_query.strip())
            if matches:
                options = {
                    f"{m['name']}, {m.get('admin1', '')} ({m.get('country', '')})".replace(",  (", " ("): m
                    for m in matches
                }
                picked_label = st.selectbox("Select match", list(options.keys()))
                if st.button("Add to Explorer", use_container_width=True):
                    chosen = options[picked_label]
                    city_key = f"{chosen['name']}, {chosen.get('country', '')}".strip(", ")
                    st.session_state.cities[city_key] = {
                        "lat": chosen["latitude"],
                        "lon": chosen["longitude"],
                        "tz": chosen.get("timezone", "auto"),
                    }
                    st.session_state.selected_city = city_key
                    st.rerun()
            else:
                st.caption("No matching locations found.")
        except requests.RequestException:
            st.caption("Geocoding service temporarily unavailable.")

city_names = list(st.session_state.cities.keys())
default_idx = (
    city_names.index(st.session_state.selected_city)
    if "selected_city" in st.session_state and st.session_state.selected_city in city_names
    else 0
)
selected_city = st.sidebar.selectbox("Active Drill-Down City", city_names, index=default_idx)

metric = st.sidebar.selectbox(
    "Climate Variable",
    ["Mean Temperature (°C)", "Monthly Precipitation (mm)"],
)
base_start, base_end = st.sidebar.slider("Baseline Reference Period", 1991, 2020, (1991, 2020))
selected_year = st.sidebar.slider("Highlight Year", 1991, 2025, 2024)

# --- Fetch Data for All Tracked Cities ---
st.title("🌡️ Global Climate & Anomaly Explorer")
st.caption(
    f"Multi-location anomaly map and city drill-down comparing **{selected_year}** against the "
    f"**{base_start}–{base_end}** baseline via Open-Meteo ERA5 reanalysis."
)

is_temp = "Temperature" in metric
unit = "°C" if is_temp else "mm"

map_rows = []
city_datasets = {}

with st.spinner("Updating multi-location climate anomalies..."):
    for name, info in st.session_state.cities.items():
        try:
            d_df = fetch_historical_daily(info["lat"], info["lon"], info["tz"], "1991-01-01", "2025-12-31")
            a_df = compute_monthly_anomalies(d_df, metric, base_start, base_end)
            city_datasets[name] = (d_df, a_df)

            yr_avg = a_df[a_df["year"] == selected_year]["anomaly"].mean()
            map_rows.append(
                {
                    "city": name,
                    "lat": info["lat"],
                    "lon": info["lon"],
                    "anomaly": round(yr_avg, 2),
                    "anomaly_label": f"{yr_avg:+.2f} {unit}",
                    "color": anomaly_to_rgba(yr_avg, is_temp),
                    "radius": 280000 if name == selected_city else 180000,
                }
            )
        except requests.RequestException:
            continue

map_df = pd.DataFrame(map_rows)

# --- Multi-Location Map View ---
st.subheader(f"Multi-Location Anomaly Map ({selected_year})")
if not map_df.empty:
    active_info = st.session_state.cities[selected_city]
    view_state = pdk.ViewState(
        latitude=active_info["lat"],
        longitude=active_info["lon"],
        zoom=1.6,
        pitch=0,
    )
    scatter_layer = pdk.Layer(
        "ScatterplotLayer",
        data=map_df,
        get_position="[lon, lat]",
        get_fill_color="color",
        get_line_color=[40, 40, 40, 180],
        line_width_min_pixels=2,
        stroked=True,
        get_radius="radius",
        radius_min_pixels=8,
        radius_max_pixels=28,
        pickable=True,
    )
    deck = pdk.Deck(
        layers=[scatter_layer],
        initial_view_state=view_state,
        tooltip={"text": "{city}\n" + f"{selected_year} Avg Anomaly: " + "{anomaly_label}"},
    )
    st.pydeck_chart(deck, use_container_width=True)

# --- Active City Drill-Down ---
st.divider()
st.subheader(f"Station Drill-Down: {selected_city}")

if selected_city not in city_datasets:
    st.error("Data unavailable for the selected city.")
    st.stop()

daily_df, anomaly_df = city_datasets[selected_city]
year_df = anomaly_df[anomaly_df["year"] == selected_year]
avg_year_anomaly = year_df["anomaly"].mean()
max_pos_row = anomaly_df.loc[anomaly_df["anomaly"].idxmax()]
max_neg_row = anomaly_df.loc[anomaly_df["anomaly"].idxmin()]

col1, col2, col3 = st.columns(3)
col1.metric(f"{selected_year} Avg Monthly Anomaly", f"{avg_year_anomaly:+.2f} {unit}")
col2.metric(
    "Largest Positive Deviation",
    f"{max_pos_row['anomaly']:+.2f} {unit}",
    f"{max_pos_row['month_name']} {int(max_pos_row['year'])}",
)
col3.metric(
    "Largest Negative Deviation",
    f"{max_neg_row['anomaly']:+.2f} {unit}",
    f"{max_neg_row['month_name']} {int(max_neg_row['year'])}",
)

left_col, right_col = st.columns(2)

with left_col:
    st.markdown("**Monthly Anomaly Timeline (1991–2025)**")
    fig_anom = px.bar(
        anomaly_df,
        x="year_month",
        y="anomaly",
        color="anomaly",
        color_continuous_scale="RdBu_r",
        color_continuous_midpoint=0,
        labels={"year_month": "Date", "anomaly": f"Anomaly ({unit})"},
    )
    fig_anom.update_layout(height=380, margin=dict(l=10, r=10, t=20, b=10))
    st.plotly_chart(fig_anom, use_container_width=True)

with right_col:
    st.markdown(f"**{selected_year} vs. {base_start}–{base_end} Baseline**")
    fig_season = go.Figure()
    fig_season.add_trace(
        go.Scatter(
            x=year_df["month_name"],
            y=year_df["baseline"],
            mode="lines+markers",
            name=f"{base_start}–{base_end} Baseline",
            line=dict(dash="dash", color="gray"),
        )
    )
    fig_season.add_trace(
        go.Scatter(
            x=year_df["month_name"],
            y=year_df["value"],
            mode="lines+markers",
            name=f"{selected_year} Observed",
            line=dict(width=3, color="#d95f02"),
        )
    )
    fig_season.update_layout(
        height=380,
        xaxis_title="Month",
        yaxis_title=metric,
        margin=dict(l=10, r=10, t=20, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    st.plotly_chart(fig_season, use_container_width=True)
