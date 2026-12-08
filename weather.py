"""Live weather from Open-Meteo (free, no key). Never raises: returns None on failure."""
import requests

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
LONDON = (51.5265, -0.1550)


def describe(code) -> str:
    try:
        c = int(code)
    except (TypeError, ValueError):
        return "mixed weather"
    if c == 0:
        return "clear sky"
    if c in (1, 2, 3):
        return "partly cloudy"
    if c in (45, 48):
        return "fog"
    if 51 <= c <= 67:
        return "rain"
    if 71 <= c <= 77:
        return "snow"
    if 80 <= c <= 82:
        return "showers"
    if c >= 95:
        return "thunderstorms"
    return "mixed weather"


def fetch_weather(lat, lon):
    """Returns (weather_dict, error_message). weather_dict is None on failure."""
    if lat is None or lon is None:
        lat, lon = LONDON
    params = {
        "latitude": lat, "longitude": lon,
        "current": "temperature_2m,apparent_temperature,precipitation,weather_code,wind_speed_10m",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "timezone": "Europe/London", "forecast_days": 1,
    }
    try:
        r = requests.get(FORECAST_URL, params=params, timeout=8)
        r.raise_for_status()
        data = r.json()
        cur, daily = data["current"], data["daily"]
        rain = daily.get("precipitation_probability_max", [None])[0]
        return {
            "temp_now_c": round(cur["temperature_2m"]),
            "feels_like_c": round(cur["apparent_temperature"]),
            "max_c": round(daily["temperature_2m_max"][0]),
            "min_c": round(daily["temperature_2m_min"][0]),
            "rain_chance_pct": int(rain) if rain is not None else 0,
            "wind_kmh": round(cur.get("wind_speed_10m") or 0),
            "summary": describe(cur.get("weather_code")),
        }, None
    except Exception as e:  # network, JSON, missing keys
        return None, f"{type(e).__name__}: {e}"


def geocode(city: str):
    """Returns (lat, lon, display_name) or None."""
    try:
        r = requests.get(GEOCODE_URL, params={"name": city, "count": 1}, timeout=8)
        r.raise_for_status()
        res = (r.json().get("results") or [])
        if not res:
            return None
        top = res[0]
        name = ", ".join(x for x in [top.get("name"), top.get("country")] if x)
        return top["latitude"], top["longitude"], name
    except Exception:
        return None
