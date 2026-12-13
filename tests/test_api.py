"""HTTP tests for the FastAPI app (needs fastapi + httpx installed)."""
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app import main  # noqa: E402
from app.config import Settings  # noqa: E402
from app.service import TripPlanner  # noqa: E402

main.planner = TripPlanner(Settings(llm_api_key=""))  # offline planner: tests never call a real AI
client = TestClient(main.app)

BODY = {"destination": "Cairo, Egypt", "startDate": "2027-02-01", "endDate": "2027-02-03",
        "travelers": 2, "budget": "low", "interests": ["history", "food"], "language": "ar"}


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_generate_trip():
    r = client.post("/ai/generate-trip", json=BODY)
    assert r.status_code == 200, r.text
    trip = r.json()
    assert len(trip["days"]) == 3 and trip["currency"] == "USD"
    assert trip["days"][0]["activities"][0]["estimatedCost"] >= 0


def test_generate_trip_validation_error():
    r = client.post("/ai/generate-trip", json={**BODY, "endDate": "2026-01-01"})
    assert r.status_code == 422
