"""
AI Travel Planner — AI service (FastAPI).

Run:   uvicorn app.main:app --reload --port 8000
Docs:  http://localhost:8000/docs  (interactive Swagger UI)
"""
import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .llm_planner import PlannerError
from .schemas import Trip, TripRequest
from .service import TripPlanner

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(
    title="AI Travel Planner — AI Service",
    description="Generates day-by-day travel itineraries with an LLM. Graduation project F27_704.",
    version="1.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

planner = TripPlanner(settings)


@app.get("/health")
def health() -> dict:
    """Quick check that the service is up and which planner it uses."""
    return {
        "status": "ok",
        "mode": planner.mode,
        "model": settings.llm_model if planner.mode == "llm" else None,
        "fallbackToMock": settings.fallback_to_mock,
        "enrichPlaces": settings.enrich_places,
    }


@app.post("/ai/generate-trip", response_model=Trip, response_model_by_alias=True)
def generate_trip(req: TripRequest) -> Trip:
    """
    Generate an itinerary. Body (camelCase, same as the frontend's TripRequest):
    destination, startDate, endDate, travelers, budget, interests, notes?, language?
    """
    try:
        return planner.generate(req)
    except PlannerError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
