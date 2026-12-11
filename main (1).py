# main.py
from __future__ import annotations
from fastmcp import FastMCP
from typing import Any, Dict, List, Optional, Tuple
import os, json, math, time, requests
from datetime import datetime, timedelta, timezone

# ---------------------------
# MCP server (FastMCP v2 style)
# ---------------------------
mcp = FastMCP("weather-mcp-demo")  # keep kwargs minimal for widest compatibility

# ---------------------------
# Config (no keys needed)
# ---------------------------
OPEN_METEO_GEOCODE = "https://geocoding-api.open-meteo.com/v1/search"
OPEN_METEO_FORECAST = "https://api.open-meteo.com/v1/forecast"
OSRM_ROUTE = "https://router.project-osrm.org/route/v1/driving"
NCM_EWS_LATEST = os.environ.get(
    "EWS_LIVE_URL", "https://meteo.ncm.gov.sa/public/ews/latest.json"
)

# ---------------------------
# Helpers
# ---------------------------

def _now_utc() -> datetime:
    return datetime.now(timezone.utc)

def _parse_datetime_range(dt_range: Optional[str]) -> Tuple[datetime, datetime]:
    """Accept ISO8601 'start/end' or JSON array '["start","end"]'; return UTC datetimes."""
    if not dt_range:
        start = _now_utc()
        return start, start + timedelta(hours=48)

    # JSON array
    if dt_range.strip().startswith("["):
        arr = json.loads(dt_range)
        s = datetime.fromisoformat(arr[0].replace("Z", "+00:00"))
        e = datetime.fromisoformat(arr[1].replace("Z", "+00:00"))
        return s.astimezone(timezone.utc), e.astimezone(timezone.utc)

    # "start/end"
    if "/" in dt_range:
        s_raw, e_raw = dt_range.split("/", 1)
        s = datetime.fromisoformat(s_raw.replace("Z", "+00:00"))
        e = datetime.fromisoformat(e_raw.replace("Z", "+00:00"))
        return s.astimezone(timezone.utc), e.astimezone(timezone.utc)

    # single timestamp → +24h
    s = datetime.fromisoformat(dt_range.replace("Z", "+00:00")).astimezone(timezone.utc)
    return s, s + timedelta(hours=24)

def _is_latlon(text: str) -> bool:
    try:
        lat_str, lon_str = [t.strip() for t in text.split(",", 1)]
        float(lat_str); float(lon_str)
        return True
    except Exception:
        return False

def _geocode(location: str) -> Dict[str, Any]:
    """Returns { name, lat, lon, country_code?, admin1? }. Supports 'lat,lon' passthrough."""
    if _is_latlon(location):
        lat_str, lon_str = [t.strip() for t in location.split(",", 1)]
        return {"name": location, "lat": float(lat_str), "lon": float(lon_str)}

    params = {"name": location, "count": 1, "language": "en", "format": "json"}
    r = requests.get(OPEN_METEO_GEOCODE, params=params, timeout=15)
    r.raise_for_status()
    data = r.json()
    if not data.get("results"):
        raise ValueError(f"Could not geocode location: {location}")
    res = data["results"][0]
    return {
        "name": res.get("name") or location,
        "lat": res["latitude"],
        "lon": res["longitude"],
        "country_code": res.get("country_code"),
        "admin1": res.get("admin1"),
    }

def _open_meteo_forecast(lat: float, lon: float) -> Dict[str, Any]:
    """Fetch wide hourly forecast; client will slice the time window."""
    hourly = [
        "temperature_2m", "apparent_temperature",
        "wind_speed_10m", "wind_direction_10m",
        "precipitation", "rain", "snowfall",
        "cloud_cover", "relative_humidity_2m",
        "weather_code"
    ]
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": ",".join(hourly),
        "forecast_days": 7,
        "timezone": "UTC",
    }
    r = requests.get(OPEN_METEO_FORECAST, params=params, timeout=20)
    r.raise_for_status()
    return r.json()

def _slice_forecast_timewindow(data: Dict[str, Any], start: datetime, end: datetime,
                               variables: Optional[List[str]]) -> Dict[str, Any]:
    """Filter hourly arrays to [start,end]; subset variables if provided."""
    hourly = data.get("hourly") or {}
    times = hourly.get("time") or []

    keymap = {
        "temperature": "temperature_2m",
        "apparent_temperature": "apparent_temperature",
        "wind_speed": "wind_speed_10m",
        "wind_direction": "wind_direction_10m",
        "precipitation": "precipitation",
        "rain": "rain",
        "snowfall": "snowfall",
        "humidity": "relative_humidity_2m",
        "cloud_cover": "cloud_cover",
        "weather_code": "weather_code",
    }
    wanted = [keymap.get(v, v) for v in variables] if variables else list(keymap.values())

    idxs: List[int] = []
    for i, ts in enumerate(times):
        t = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(timezone.utc)
        if start <= t <= end:
            idxs.append(i)

    out: Dict[str, Any] = {"time": [times[i] for i in idxs]}
    for k in wanted:
        arr = hourly.get(k)
        if isinstance(arr, list):
            out[k] = [arr[i] for i in idxs]
    out["_meta"] = {"source": "open-meteo", "start": start.isoformat(), "end": end.isoformat()}
    return out

def _simple_summary(slice_data: Dict[str, Any], lang: str = "en") -> str:
    """Tiny textual summary from a sliced forecast."""
    times = slice_data.get("time") or []
    if not times:
        return "No data for the requested time window." if lang == "en" else "لا توجد بيانات للفترة المطلوبة."
    temp = slice_data.get("temperature_2m") or slice_data.get("temperature")
    wind = slice_data.get("wind_speed_10m") or slice_data.get("wind_speed")
    precip = slice_data.get("precipitation")
    tmin = min(temp) if temp else None
    tmax = max(temp) if temp else None
    wmax = max(wind) if wind else None
    psum = sum(precip) if precip else 0.0

    if lang.lower().startswith("ar"):
        parts = []
        if tmin is not None and tmax is not None:
            parts.append(f"درجة الحرارة بين {round(tmin)}–{round(tmax)}°C")
        if wmax is not None:
            parts.append(f"رياح حتى {round(wmax)} كم/س")
        if psum:
            parts.append(f"إجمالي هطول {round(psum,1)} مم")
        return "، ".join(parts) if parts else "لا توجد معلومات كافية."
    else:
        parts = []
        if tmin is not None and tmax is not None:
            parts.append(f"Temp {round(tmin)}–{round(tmax)}°C")
        if wmax is not None:
            parts.append(f"Winds up to {round(wmax)} km/h")
        if psum:
            parts.append(f"Total precip {round(psum,1)} mm")
        return ", ".join(parts) if parts else "Not enough data."

def _weather_emoji(code: int) -> str:
    """Rudimentary mapping of Open-Meteo weather_code → emoji."""
    if code in (0,): return "☀️"
    if code in (1, 2): return "🌤️"
    if code in (3,): return "☁️"
    if code in (45, 48): return "🌫️"
    if code in (51, 53, 55, 56, 57): return "🌦️"
    if code in (61, 63, 65): return "🌧️"
    if code in (66, 67): return "🌧️❄️"
    if code in (71, 73, 75, 77, 85, 86): return "🌨️"
    if code in (80, 81, 82): return "🌦️"
    if code in (95,): return "⛈️"
    if code in (96, 99): return "⛈️⚠️"
    return "🌡️"

def _make_leaflet_html(feature_collection: dict) -> str:
    """Self-contained Leaflet page that renders the provided FeatureCollection."""
    return f"""<!doctype html>
<html>
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Route Map</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
<style>html,body,#map{{height:100%;margin:0}} .label{{background:#fff;padding:2px 6px;border-radius:6px;border:1px solid #ccc;font:12px/1.2 sans-serif}}</style>
</head>
<body>
<div id="map"></div>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
const fc = {feature_collection!r};
const map = L.map('map');
L.tileLayer('https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{ maxZoom: 19 }}).addTo(map);
const gj = L.geoJSON(fc, {{
  style: f => (f.geometry.type==='LineString' ? {{weight:4}} : null),
  pointToLayer: (f, latlng) => L.marker(latlng)
}}).addTo(map);
map.fitBounds(gj.getBounds(), {{ padding:[20,20] }});
</script>
</body>
</html>"""

def _make_forecast_card_html(loc: Dict[str, Any], slice_data: Dict[str, Any], lang: str = "en") -> str:
    """Simple visual forecast card (next 6 hours) as standalone HTML."""
    times = slice_data.get("time", [])[:6]
    temps = (slice_data.get("temperature_2m") or [])[:6]
    winds = (slice_data.get("wind_speed_10m") or [])[:6]
    precs = (slice_data.get("precipitation") or [])[:6]
    codes = (slice_data.get("weather_code") or [])[:6]
    rows = []
    for i, t in enumerate(times):
        code = int(codes[i]) if i < len(codes) and codes[i] is not None else 0
        rows.append(f"""
          <div class="slot">
            <div class="time">{t[11:16]}Z</div>
            <div class="icon">{_weather_emoji(code)}</div>
            <div class="temp">{'' if i>=len(temps) or temps[i] is None else round(temps[i])}°</div>
            <div class="meta">
              <span>💨 {'' if i>=len(winds) or winds[i] is None else round(winds[i])} km/h</span>
              <span>🌧 {'' if i>=len(precs) or precs[i] is None else round(precs[i],1)} mm</span>
            </div>
          </div>
        """)
    title = loc.get("name") or f"{loc['lat']:.3f},{loc['lon']:.3f}"
    subtitle = "Next 6 hours" if lang=="en" else "الساعات الست القادمة"
    return f"""<!doctype html>
<html><head><meta charset="utf-8"/>
<style>
.card{{font:14px/1.3 ui-sans-serif,system-ui;background:#fff;border:1px solid #e5e7eb;border-radius:14px;max-width:560px;box-shadow:0 8px 24px rgba(0,0,0,.08);}}
.header{{display:flex;justify-content:space-between;align-items:center;padding:12px 16px;border-bottom:1px solid #f1f5f9}}
.title{{font-weight:600}}
.subtitle{{color:#64748b;font-size:12px}}
.row{{display:flex;gap:8px;padding:12px 10px;flex-wrap:wrap}}
.slot{{flex:1 1 80px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:8px;min-width:80px;text-align:center}}
.time{{font-size:12px;color:#64748b}}
.icon{{font-size:20px;margin:6px 0}}
.temp{{font-weight:700}}
.meta{{font-size:12px;color:#475569;display:flex;gap:8px;justify-content:center;margin-top:4px}}
</style></head>
<body>
<div class="card">
  <div class="header"><div class="title">{title}</div><div class="subtitle">{subtitle}</div></div>
  <div class="row">{''.join(rows)}</div>
</div>
</body></html>"""

def _sample_along_route(coords: List[List[float]], every_km: float = 50.0) -> List[Tuple[float, float, float]]:
    """Down-sample a LineString [[lon,lat], ...] every ~every_km; return [(lat,lon, cum_km)]."""
    def hav_km(a: Tuple[float,float], b: Tuple[float,float]) -> float:
        R = 6371.0
        lat1, lon1 = math.radians(a[1]), math.radians(a[0])
        lat2, lon2 = math.radians(b[1]), math.radians(b[0])
        dlat = lat2 - lat1; dlon = lon2 - lon1
        h = math.sin(dlat/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
        return 2*R*math.asin(math.sqrt(h))
    out: List[Tuple[float,float,float]] = []
    if not coords: return out
    accum = 0.0
    last = coords[0]
    out.append( (last[1], last[0], 0.0) )
    for pt in coords[1:]:
        d = hav_km(last, pt); accum += d
        if accum >= (out[-1][2] + every_km) or pt == coords[-1]:
            out.append( (pt[1], pt[0], accum) )
        last = pt
    return out

# ---------------------------
# TOOLS
# ---------------------------

@mcp.tool()
def get_forecast(
    location: str,
    datetime_range: Optional[str] = None,
    variables: Optional[List[str]] = None,
    language: str = "en"
) -> Dict[str, Any]:
    """Detailed hourly forecast arrays for a location/time window."""
    loc = _geocode(location)
    start, end = _parse_datetime_range(datetime_range)
    raw = _open_meteo_forecast(loc["lat"], loc["lon"])
    sliced = _slice_forecast_timewindow(raw, start, end, variables)
    sliced["location_info"] = loc
    return sliced

@mcp.tool()
def summarize_forecast(
    location: str,
    language: str = "en"
) -> Dict[str, Any]:
    """Human-readable 24h summary + preview arrays + simple visual card HTML."""
    loc = _geocode(location)
    start = _now_utc()
    end = start + timedelta(hours=24)
    raw = _open_meteo_forecast(loc["lat"], loc["lon"])
    sliced = _slice_forecast_timewindow(raw, start, end, None)
    text = _simple_summary(sliced, lang=language)
    card_html = _make_forecast_card_html(loc, sliced, lang=language)
    return {
        "location_info": loc,
        "window_utc": {"start": start.isoformat(), "end": end.isoformat()},
        "summary": text,
        "preview": {
            "time": sliced.get("time", [])[:6],
            "temperature_2m": (sliced.get("temperature_2m") or [])[:6],
            "precipitation": (sliced.get("precipitation") or [])[:6],
            "wind_speed_10m": (sliced.get("wind_speed_10m") or [])[:6],
        },
        "visuals": {
            "forecast_card_html": card_html
        }
    }

@mcp.tool()
def get_alerts(
    location: str,
    severity: Optional[str] = None,
    language: str = "en"
) -> Dict[str, Any]:
    """Robust parser for NCM EWS latest.json; accepts multiple JSON shapes."""
    loc = _geocode(location)

    def _extract_features(payload) -> List[Dict[str, Any]]:
        if isinstance(payload, dict) and isinstance(payload.get("features"), list):
            return payload["features"]
        for k in ("alerts", "data", "items", "results", "records"):
            v = payload.get(k) if isinstance(payload, dict) else None
            if isinstance(v, dict) and isinstance(v.get("features"), list):
                return v["features"]
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return v
        if isinstance(payload, list) and payload and isinstance(payload[0], dict):
            return payload
        if isinstance(payload, dict) and any(k in payload for k in ("properties","title","event","priority")):
            return [payload]
        return []

    def _props_of(feature: Dict[str, Any]) -> Dict[str, Any]:
        if "properties" in feature and isinstance(feature["properties"], dict):
            return feature["properties"]
        return feature

    def _norm_sev(p: Dict[str, Any]) -> str:
        for k in ("severity","priority","priorityName","priority_name","level","severityEn","severityAr","severity_ar"):
            if p.get(k): return str(p[k]).lower()
        for k in ("category","categories","tags"):
            v = p.get(k)
            if isinstance(v, str): return v.lower()
            if isinstance(v, list) and v: return str(v[0]).lower()
        return ""

    def _pick_title(p: Dict[str, Any]) -> str:
        for k in ("title","event","headline","titleEn","titleAr","name","event_name"):
            if p.get(k): return str(p[k])
        return "Alert"

    def _pick_areas(p: Dict[str, Any]):
        for k in ("areas","areaDesc","area","area_name","affected","zones"):
            if p.get(k): return p[k]
        return None

    alerts: List[Dict[str, Any]] = []
    msg = None
    try:
        r = requests.get(NCM_EWS_LATEST, timeout=25)
        r.raise_for_status()
        data = r.json()
        feats = _extract_features(data)

        for f in feats:
            p = _props_of(f)
            sev_norm = _norm_sev(p)
            if severity and severity.lower() not in sev_norm:
                continue
            alerts.append({
                "title": _pick_title(p),
                "severity": p.get("severity") or p.get("priority") or p.get("level") or sev_norm,
                "starts_at": p.get("onset") or p.get("effective") or p.get("start") or p.get("startsAt"),
                "ends_at": p.get("expires") or p.get("end") or p.get("endsAt"),
                "areas": _pick_areas(p),
                "description": p.get("description") or p.get("instruction") or p.get("details") or p.get("desc"),
                "raw": p
            })

        if not alerts:
            msg = "No active alerts (parsed JSON but none matched filters)." if language == "en" \
                  else "لا توجد تنبيهات نشطة (تمت قراءة البيانات ولكن لم يتم العثور على شيء يطابق المرشِّحات)."
    except Exception as e:
        msg = f"Alert source unavailable: {e!s}"

    return {
        "location_info": loc,
        "source": "NCM EWS latest.json",
        "alerts": alerts,
        "message": msg
    }

@mcp.tool()
def plan_travel_weather_route(
    departure: str,
    destination: str,
    start_time: Optional[str] = None
) -> Dict[str, Any]:
    """
    Plans a route and overlays weather along the journey.
    Returns:
      - route.distance_km / duration_min
      - visuals.map_geojson: FeatureCollection (line + waypoints)
      - timeline: list of {km,t_iso,lat,lon,temperature_C,wind_kmh,precip_mm,weather_code,emoji}
      - visuals.map_html: ready-to-render Leaflet HTML
      - visuals.timeline_html: compact HTML table of conditions
    """
    dep = _geocode(departure)
    dst = _geocode(destination)
    st = datetime.fromisoformat(start_time.replace("Z", "+00:00")).astimezone(timezone.utc) if start_time else _now_utc()

    # Route via OSRM (public demo)
    osrm_url = f"{OSRM_ROUTE}/{dep['lon']},{dep['lat']};{dst['lon']},{dst['lat']}"
    rr = requests.get(osrm_url, params={"overview":"full","geometries":"geojson"}, timeout=25)
    rr.raise_for_status()
    rj = rr.json()
    if not rj.get("routes"):
        raise ValueError("No route found.")
    route = rj["routes"][0]
    coords: List[List[float]] = route["geometry"]["coordinates"]
    distance_km = route["distance"] / 1000.0
    duration_min = route["duration"] / 60.0

    # Sample along route
    samples_llk = _sample_along_route(coords, every_km=50.0)  # (lat,lon,km)
    speed_kmh = 90.0  # ETA heuristic
    timeline: List[Dict[str, Any]] = []

    for (lat, lon, km_here) in samples_llk:
        eta_hours = km_here / speed_kmh
        t_here = (st + timedelta(hours=eta_hours)).replace(microsecond=0)
        raw = _open_meteo_forecast(lat, lon)
        hourly = raw.get("hourly", {})
        times = hourly.get("time") or []
        if not times:
            continue
        idx = min(
            range(len(times)),
            key=lambda i: abs(datetime.fromisoformat(times[i].replace("Z","+00:00")).timestamp() - t_here.timestamp())
        )
        def _get(k, default=None):
            arr = hourly.get(k)
            return (arr[idx] if isinstance(arr, list) and idx < len(arr) else default)

        code = int(_get("weather_code", 0) or 0)
        timeline.append({
            "km": round(km_here, 1),
            "lat": lat,
            "lon": lon,
            "t_iso": t_here.isoformat().replace("+00:00","Z"),
            "temperature_C": _get("temperature_2m"),
            "wind_kmh": _get("wind_speed_10m"),
            "precip_mm": _get("precipitation", 0.0),
            "weather_code": code,
            "emoji": _weather_emoji(code),
        })
        time.sleep(0.25)  # be gentle with free API

    # Build map FeatureCollection (route + waypoints)
    features: List[Dict[str, Any]] = [{
        "type": "Feature",
        "geometry": {"type":"LineString","coordinates": coords},
        "properties": {"source":"OSRM demo","name":"Route"}
    }]
    for row in timeline:
        features.append({
            "type":"Feature",
            "geometry":{"type":"Point","coordinates":[row["lon"], row["lat"]]},
            "properties":{
                "name": f'KM {row["km"]}',
                "eta": row["t_iso"],
                "emoji": row["emoji"],
                "temp_C": row["temperature_C"],
                "wind_kmh": row["wind_kmh"],
                "precip_mm": row["precip_mm"]
            }
        })
    feature_collection = {"type":"FeatureCollection","features":features}

    # Summary
    if timeline:
        worst_precip = max((s["precip_mm"] or 0.0) for s in timeline)
        max_wind = max((s["wind_kmh"] or 0.0) for s in timeline)
        summary = f"Approx. {round(distance_km)} km / {round(duration_min)} min. Peak precip ~{round(worst_precip,1)} mm/h; peak wind ~{round(max_wind)} km/h."
    else:
        summary = "Route computed, but no weather samples could be retrieved."

    # Timeline HTML
    timeline_rows = "\n".join(
        f"<tr><td>{r['emoji']}</td><td>{r['t_iso']}</td><td>{r['km']}</td>"
        f"<td>{'' if r['temperature_C'] is None else round(r['temperature_C'])}°C</td>"
        f"<td>{'' if r['wind_kmh'] is None else round(r['wind_kmh'])} km/h</td>"
        f"<td>{'' if r['precip_mm'] is None else round(r['precip_mm'],1)} mm</td></tr>"
        for r in timeline
    )
    timeline_html = f"""
<table style="border-collapse:collapse;font:14px/1.3 sans-serif">
<thead><tr style="background:#f6f6f6">
<th style="padding:6px 8px">Cond</th>
<th style="padding:6px 8px">ETA (UTC)</th>
<th style="padding:6px 8px">KM</th>
<th style="padding:6px 8px">Temp</th>
<th style="padding:6px 8px">Wind</th>
<th style="padding:6px 8px">Precip</th>
</tr></thead>
<tbody>{timeline_rows}</tbody>
</table>
""".strip()

    return {
        "route": {
            "distance_km": round(distance_km, 1),
            "duration_min": round(duration_min, 1)
        },
        "timeline": timeline,
        "summary": summary,
        "visuals": {
            "map_geojson": feature_collection,
            "map_html": _make_leaflet_html(feature_collection),
            "timeline_html": timeline_html
        },
        "_meta": {
            "departure": dep, "destination": dst,
            "start_time_utc": st.isoformat().replace("+00:00","Z")
        }
    }

# ---------------------------
# Standalone run (optional)
# ---------------------------
if __name__ == "__main__":
    mcp.run()
