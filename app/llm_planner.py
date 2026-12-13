"""
Trip planning with an LLM (any OpenAI-compatible API: Groq, Gemini, OpenAI...).

Flow:
  1. Build the prompt from the user's TripRequest.
  2. Ask the model for JSON.
  3. Parse + validate + clean the answer (right number of days, valid times,
     known categories, non-negative costs).
  4. If invalid, send the error back to the model and retry.
  5. Compute dates and the total cost in code and return a Trip.
"""
from __future__ import annotations

import json
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Protocol

from pydantic import ValidationError

from . import prompts
from .pricing import default_accommodation, total_cost
from .schemas import INTERESTS, Activity, DayPlan, Trip, TripRequest

log = logging.getLogger("planner.llm")


class PlannerError(Exception):
    """The LLM could not produce a usable itinerary."""


class ChatClient(Protocol):
    """Anything that can answer a chat request with text. Lets tests use a fake client."""

    def complete(self, messages: list[dict[str, str]]) -> str: ...


class OpenAICompatibleClient:
    def __init__(self, api_key: str, base_url: str, model: str, timeout: float = 60):
        from openai import OpenAI  # imported here so tests run without the package

        self._client = OpenAI(api_key=api_key, base_url=base_url, timeout=timeout, max_retries=1)
        self.model = model

    def complete(self, messages: list[dict[str, str]]) -> str:
        kwargs: dict[str, Any] = dict(model=self.model, messages=messages, temperature=0.7)
        try:
            resp = self._client.chat.completions.create(response_format={"type": "json_object"}, **kwargs)
        except Exception as e:  # some providers/models reject response_format — retry without it
            if "response_format" not in str(e) and "json" not in str(e).lower():
                raise
            resp = self._client.chat.completions.create(**kwargs)
        return resp.choices[0].message.content or ""


# ---------- parsing & cleaning ----------

_TIME = re.compile(r"(\d{1,2})[:.](\d{2})")


def extract_json(text: str) -> dict[str, Any]:
    """Accepts plain JSON, JSON inside ```fences```, or JSON with text around it."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    if not text.startswith("{"):
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end == -1:
            raise PlannerError("the answer did not contain a JSON object")
        text = text[start : end + 1]
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise PlannerError(f"invalid JSON ({e.msg} at position {e.pos})") from e
    if not isinstance(data, dict):
        raise PlannerError("the JSON root must be an object")
    return data


def _clean_time(value: Any) -> str:
    m = _TIME.search(str(value))
    if not m:
        return "09:00"
    h, mi = min(int(m.group(1)), 23), min(int(m.group(2)), 59)
    return f"{h:02d}:{mi:02d}"


def _clean_category(value: Any, fallback: str) -> str:
    v = str(value or "").strip().lower()
    if v in INTERESTS:
        return v
    for known in INTERESTS:  # e.g. "Food & drinks" -> food
        if known in v or v.rstrip("s") == known.rstrip("s"):
            return known
    return fallback


def _num(value: Any) -> float:
    try:
        return max(0.0, round(float(str(value).replace("$", "").replace(",", "")), 2))
    except (TypeError, ValueError):
        return 0.0


def build_trip(req: TripRequest, data: dict[str, Any], generated_by: str) -> Trip:
    """Turns the model's raw JSON into a validated Trip, or raises PlannerError explaining what is wrong."""
    raw_days = data.get("days")
    if not isinstance(raw_days, list) or not raw_days:
        raise PlannerError('"days" must be a non-empty list')
    if len(raw_days) < req.num_days:
        raise PlannerError(f'"days" has {len(raw_days)} items but the trip needs exactly {req.num_days}')
    raw_days = raw_days[: req.num_days]  # extra days are dropped

    fallback_cat = (req.interests or ["culture"])[0]
    days: list[DayPlan] = []
    for i, d in enumerate(raw_days):
        if not isinstance(d, dict):
            raise PlannerError(f"day {i + 1} is not an object")
        acts_raw = d.get("activities")
        if not isinstance(acts_raw, list) or not acts_raw:
            raise PlannerError(f"day {i + 1} has no activities")
        try:
            acts = [
                Activity(
                    time=_clean_time(a.get("time")),
                    title=str(a.get("title") or "").strip() or "Free time",
                    description=str(a.get("description") or "").strip(),
                    location=str(a.get("location") or "").strip() or req.destination,
                    category=_clean_category(a.get("category"), fallback_cat),
                    estimated_cost=_num(a.get("estimatedCost", a.get("estimated_cost", 0))),
                )
                for a in acts_raw
                if isinstance(a, dict)
            ]
        except ValidationError as e:
            raise PlannerError(f"day {i + 1} has an invalid activity: {e.errors()[0]['msg']}") from e
        if not acts:
            raise PlannerError(f"day {i + 1} has no valid activities")
        acts.sort(key=lambda a: a.time)
        days.append(
            DayPlan(
                day=i + 1,
                date=req.start_date + timedelta(days=i),
                title=str(d.get("title") or "").strip() or f"Day {i + 1}",
                activities=acts,
            )
        )

    tips = [str(t).strip() for t in data.get("tips") or [] if str(t).strip()][:6]
    per_night = _num(data.get("accommodationPerNight")) or default_accommodation(req.budget, req.travelers)

    return Trip(
        id=str(uuid.uuid4()),
        destination=req.destination,
        start_date=req.start_date,
        end_date=req.end_date,
        travelers=req.travelers,
        budget=req.budget,
        interests=req.interests or ["culture", "food", "nature"],
        notes=req.notes,
        days=days,
        tips=tips,
        estimated_total=total_cost(days, per_night, req.num_days),
        currency="USD",
        created_at=datetime.now(timezone.utc),
        generated_by=generated_by,
    )


def plan_with_llm(req: TripRequest, client: ChatClient, model_name: str, max_attempts: int = 2) -> Trip:
    messages = [
        {"role": "system", "content": prompts.SYSTEM_PROMPT},
        {"role": "user", "content": prompts.user_prompt(req)},
    ]
    last_error = "unknown error"
    for attempt in range(1, max_attempts + 1):
        answer = client.complete(messages)
        try:
            return build_trip(req, extract_json(answer), generated_by=f"llm:{model_name}")
        except PlannerError as e:
            last_error = str(e)
            log.warning("attempt %d/%d rejected: %s", attempt, max_attempts, last_error)
            messages += [
                {"role": "assistant", "content": answer[:4000]},
                {"role": "user", "content": prompts.repair_prompt(last_error)},
            ]
    raise PlannerError(f"the AI did not return a valid itinerary after {max_attempts} attempts: {last_error}")
