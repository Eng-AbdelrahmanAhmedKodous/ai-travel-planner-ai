"""
Optional: adds map coordinates (lat/lng) to activities using OpenStreetMap's
free Nominatim geocoder. Policy: max 1 request per second and a real User-Agent.
https://operations.osmfoundation.org/policies/nominatim/
"""
import json
import logging
import time
import urllib.parse
import urllib.request
from functools import lru_cache

from .schemas import Trip

log = logging.getLogger("planner.places")
_NOMINATIM = "https://nominatim.openstreetmap.org/search"
_HEADERS = {"User-Agent": "AI-Travel-Planner-Graduation-Project/1.0 (student project)"}
_last_call = 0.0


@lru_cache(maxsize=2048)
def geocode(query: str) -> tuple[float, float] | None:
    global _last_call
    wait = 1.0 - (time.monotonic() - _last_call)
    if wait > 0:
        time.sleep(wait)
    _last_call = time.monotonic()
    url = f"{_NOMINATIM}?{urllib.parse.urlencode({'q': query, 'format': 'json', 'limit': 1})}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=_HEADERS), timeout=8) as r:
            results = json.loads(r.read().decode())
    except Exception as e:  # network problems must never break trip generation
        log.warning("geocoding failed for %r: %s", query, e)
        return None
    if not results:
        return None
    return float(results[0]["lat"]), float(results[0]["lon"])


def enrich_with_coordinates(trip: Trip) -> Trip:
    for day in trip.days:
        for a in day.activities:
            coords = geocode(a.location) or geocode(f"{a.title}, {trip.destination}")
            if coords:
                a.lat, a.lng = coords
    return trip
