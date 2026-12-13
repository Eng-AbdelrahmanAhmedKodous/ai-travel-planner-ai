"""
End-to-end check against the RUNNING service (http://localhost:8000).
Generates one English and one Arabic trip with the real AI and saves a summary
to scripts/smoke_result.json.   Run:  .venv\\Scripts\\python.exe scripts\\smoke_test.py
"""
import json
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

BASE = "http://localhost:8000"
OUT = Path(__file__).with_name("smoke_result.json")


def call(path, body=None):
    req = urllib.request.Request(BASE + path, method="POST" if body else "GET",
                                 data=json.dumps(body).encode() if body else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode())


start = date.today() + timedelta(days=30)
cases = [
    {"destination": "Istanbul, Türkiye", "budget": "medium", "interests": ["culture", "food"], "travelers": 2, "language": "en", "notes": "vegetarian"},
    {"destination": "Luxor, Egypt", "budget": "low", "interests": ["history", "nature"], "travelers": 3, "language": "ar"},
]
result = {"health": None, "trips": []}
try:
    result["health"] = call("/health")
    for c in cases:
        body = {**c, "startDate": start.isoformat(), "endDate": (start + timedelta(days=2)).isoformat()}
        t0 = time.time()
        try:
            trip = call("/ai/generate-trip", body)
            result["trips"].append({
                "request": c["destination"] + " / " + c["language"],
                "seconds": round(time.time() - t0, 1),
                "generatedBy": trip.get("generatedBy"),
                "days": [{"title": d["title"], "activities": [f'{a["time"]} {a["title"]} [{a["category"]}] ${a["estimatedCost"]} @ {a["location"]}' for a in d["activities"]]} for d in trip["days"]],
                "tips": trip["tips"],
                "estimatedTotal": trip["estimatedTotal"],
            })
        except urllib.error.HTTPError as e:
            result["trips"].append({"request": c["destination"], "error": f"HTTP {e.code}: {e.read().decode()[:500]}"})
except Exception as e:
    result["error"] = repr(e)

OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(result, ensure_ascii=False, indent=2))
