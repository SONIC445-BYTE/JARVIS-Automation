"""
Weather (ported from Weather_Check/, v3.24). ONLINE: needs internet.

What leaves the PC: only the place name (to Open-Meteo's geocoder) and its
coordinates (to Open-Meteo's forecast API). Open-Meteo is free, needs no key
and allows non-commercial use; commercial deployment needs their paid plan
or a self-hosted instance (it is open source). The old code scraped Google's
results page, which breaks whenever Google changes its HTML and is against
Google's terms.

Home place: "my city is Jhargram", or JARVIS_HOME_CITY. "weather in Kolkata" works
without it.
"""
from __future__ import annotations

import os
from typing import Callable, Dict, List, Optional

from AgentCore import stays_here

from .base import Skill, SkillResult

GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

_WMO = {0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "freezing fog",
        51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 56: "freezing drizzle", 57: "freezing drizzle",
        61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "freezing rain",
        71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains", 80: "light showers", 81: "showers",
        82: "violent showers", 85: "snow showers", 86: "heavy snow showers", 95: "thunderstorm",
        96: "thunderstorm with hail", 99: "thunderstorm with heavy hail"}


def _http_get_json(url: str, params: Dict) -> Dict:
    import requests
    r = requests.get(url, params=params, timeout=8)
    r.raise_for_status()
    return r.json()


def get_weather(place: str, http: Callable[[str, Dict], Dict] = _http_get_json) -> SkillResult:
    try:
        stays_here.check(place, stays_here.SAID)
        geo = http(GEO_URL, {"name": place, "count": 1, "language": "en", "format": "json"})
        hits = geo.get("results") or []
        if not hits:
            return SkillResult(f"I couldn't find a place called {place}.", ok=False)
        p = hits[0]
        fc = http(FORECAST_URL, {"latitude": p["latitude"], "longitude": p["longitude"],
                                 "current": "temperature_2m,relative_humidity_2m,weather_code",
                                 "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                                 "timezone": "auto", "forecast_days": 1})
    except stays_here.StaysHere as e:
        return SkillResult(str(e), ok=False)
    except ImportError:
        return SkillResult("Weather needs the requests library, which isn't installed.", ok=False)
    except Exception as e:
        return SkillResult(f"I couldn't get the weather; I may be offline. ({type(e).__name__})", ok=False)
    cur, day = fc.get("current", {}), fc.get("daily", {})
    try:
        desc = _WMO.get(int(cur["weather_code"]), "unknown conditions")
        text = (f"In {p['name']} it's {round(cur['temperature_2m'])} degrees with {desc}, "
                f"humidity {round(cur['relative_humidity_2m'])} percent.")
        if day.get("temperature_2m_max"):
            text += f" Today: high {round(day['temperature_2m_max'][0])}, low {round(day['temperature_2m_min'][0])}"
            rain = (day.get("precipitation_probability_max") or [None])[0]
            text += f", {rain} percent chance of rain." if rain is not None else "."
    except (KeyError, TypeError, ValueError, IndexError):
        return SkillResult("The weather service answered in a format I didn't expect.", ok=False)
    return SkillResult(text)


def make_skills(http: Callable[[str, Dict], Dict] = _http_get_json,
                home: Optional[Callable[[], str]] = None) -> List[Skill]:
    def kept() -> str:
        from AgentCore.about_you import city
        return city() or os.environ.get("JARVIS_HOME_CITY", "").strip()  # what was said wins
    home = home or kept

    def handle(m, text):
        place = (m.group("place") or "").strip(" ?.,") if "place" in m.re.groupindex else ""
        place = place or home()
        if not place:
            return SkillResult("Which city? Say 'my city is' and the place, and I'll remember it.", ok=False)
        return get_weather(place, http)

    return [Skill("weather", [
        r"^(?:what(?:'s| is) the |how(?:'s| is) the |check (?:the )?|tell me the |get the )?weather(?: like)?(?: today| now)?(?: (?:in|at|for) (?P<place>[a-z .'-]+?))?(?: today| now)?\??$",
        r"^(?:is it|will it) (?:going to )?(?:rain|be hot|be cold)(?: today)?(?: (?:in|at) (?P<place>[a-z .'-]+?))?\??$",
    ], handle)]
