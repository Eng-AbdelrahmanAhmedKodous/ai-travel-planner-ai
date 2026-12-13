"""Tests for the planning logic. Run: python -m pytest -q"""
import json
from datetime import date

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.llm_planner import PlannerError, build_trip, extract_json, plan_with_llm
from app.mock_planner import plan_offline
from app.schemas import TripRequest
from app.service import TripPlanner


def make_req(**kw) -> TripRequest:
    base = dict(destination="Rome, Italy", startDate="2027-03-10", endDate="2027-03-12", travelers=2,
                budget="medium", interests=["history", "food"], language="en")
    base.update(kw)
    return TripRequest.model_validate(base)


def llm_answer(n_days: int, **extra) -> str:
    day = {"title": "Ancient Rome", "activities": [
        {"time": "9:00", "title": "Colosseum", "description": "Book ahead.", "location": "Colosseum, Rome", "category": "History", "estimatedCost": "$48"},
        {"time": "13:00", "title": "Lunch", "description": "Carbonara.", "location": "Trattoria Luzzi, Rome", "category": "food & drinks", "estimatedCost": 30},
    ]}
    return json.dumps({"days": [day] * n_days, "accommodationPerNight": 120, "tips": ["Tip 1", "Tip 2"], **extra})


class FakeClient:
    """Plays back prepared answers instead of calling a real LLM."""

    def __init__(self, *answers: str):
        self.answers = list(answers)
        self.calls: list[list[dict]] = []

    def complete(self, messages):
        self.calls.append(list(messages))
        return self.answers.pop(0)


# ---------- request validation ----------

def test_request_accepts_camel_case_and_counts_days():
    req = make_req()
    assert req.num_days == 3 and req.start_date == date(2027, 3, 10)


@pytest.mark.parametrize("bad", [
    dict(endDate="2027-03-01"),          # end before start
    dict(endDate="2027-04-30"),          # longer than 14 days
    dict(travelers=0),
    dict(budget="cheap"),
    dict(interests=["skydiving"]),
    dict(destination=" "),
])
def test_request_rejects_bad_input(bad):
    with pytest.raises(ValidationError):
        make_req(**bad)


# ---------- parsing the LLM answer ----------

def test_extract_json_handles_code_fences_and_extra_text():
    assert extract_json('Sure!\n```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Here you go: {"a": 2} hope it helps') == {"a": 2}
    with pytest.raises(PlannerError):
        extract_json("no json here")


def test_build_trip_cleans_and_computes_totals():
    req = make_req()
    trip = build_trip(req, json.loads(llm_answer(3)), "llm:test")
    assert [d.day for d in trip.days] == [1, 2, 3]
    assert trip.days[2].date == date(2027, 3, 12)
    first = trip.days[0].activities[0]
    assert first.time == "09:00"                      # "9:00" normalised
    assert first.category == "history"               # "History" normalised
    assert first.estimated_cost == 48                # "$48" parsed
    assert trip.days[0].activities[1].category == "food"
    # total = activities (3 days x 78) + 2 nights x 120 — computed in code, not by the LLM
    assert trip.estimated_total == 3 * 78 + 2 * 120


def test_build_trip_trims_extra_days_and_rejects_missing_days():
    assert len(build_trip(make_req(), json.loads(llm_answer(5)), "x").days) == 3
    with pytest.raises(PlannerError, match="needs exactly 3"):
        build_trip(make_req(), json.loads(llm_answer(2)), "x")


def test_plan_with_llm_retries_with_the_error_message():
    client = FakeClient("not json at all", llm_answer(3))
    trip = plan_with_llm(make_req(), client, "fake-model", max_attempts=2)
    assert trip.generated_by == "llm:fake-model"
    assert len(client.calls) == 2
    assert "could not be used" in client.calls[1][-1]["content"]


def test_plan_with_llm_gives_up_after_max_attempts():
    with pytest.raises(PlannerError, match="after 2 attempts"):
        plan_with_llm(make_req(), FakeClient("{}", "{}"), "m", max_attempts=2)


def test_prompt_asks_for_arabic_when_language_is_ar():
    client = FakeClient(llm_answer(3))
    plan_with_llm(make_req(language="ar"), client, "m")
    assert "Arabic" in client.calls[0][1]["content"]


# ---------- offline planner & service ----------

@pytest.mark.parametrize("lang", ["en", "ar"])
def test_offline_planner_shape(lang):
    trip = plan_offline(make_req(language=lang, endDate="2027-03-14", travelers=3, budget="low"))
    assert len(trip.days) == 5 and trip.generated_by == "mock"
    assert all(len(d.activities) == 4 for d in trip.days)
    assert trip.estimated_total > 0
    if lang == "ar":
        assert "الوصول" in trip.days[0].title


def test_service_falls_back_to_offline_when_llm_fails():
    class Broken:
        def complete(self, messages):
            raise TimeoutError("network down")

    planner = TripPlanner(Settings(llm_api_key="x", fallback_to_mock=True), client=Broken())
    assert planner.generate(make_req()).generated_by == "mock"

    strict = TripPlanner(Settings(llm_api_key="x", fallback_to_mock=False), client=Broken())
    with pytest.raises(PlannerError):
        strict.generate(make_req())


def test_trip_json_is_camel_case_for_the_frontend():
    data = json.loads(plan_offline(make_req()).model_dump_json(by_alias=True))
    assert {"startDate", "endDate", "estimatedTotal", "createdAt"} <= data.keys()
    assert "estimatedCost" in data["days"][0]["activities"][0]
    assert data["startDate"] == "2027-03-10"
