"""Prompts sent to the LLM. Kept in one place so they are easy to tune and document."""
import json

from .schemas import INTERESTS, TripRequest

BUDGET_GUIDE = {
    "low": "budget traveller: hostels or 2★ hotels, street food and cheap local eateries, public transport, many free sights",
    "medium": "moderate: 3–4★ hotels, mid-range local restaurants, mix of taxis and public transport, paid main attractions",
    "high": "luxury: 5★ hotels, fine dining, private transfers and private guided tours",
}

SYSTEM_PROMPT = f"""You are an expert travel planner. You create realistic, well-paced day-by-day itineraries.

Return ONLY a JSON object (no markdown, no comments) with exactly this shape:
{{
  "days": [
    {{
      "title": "short theme of the day",
      "activities": [
        {{
          "time": "HH:MM (24h)",
          "title": "name of the activity or place",
          "description": "1-2 sentences: what to do and a practical tip",
          "location": "Real, specific place name, City",
          "category": one of {INTERESTS},
          "estimatedCost": number (USD, total for the whole group, 0 if free)
        }}
      ]
    }}
  ],
  "accommodationPerNight": number (USD per night for the whole group, matching the budget level),
  "tips": ["3 to 5 short, practical tips specific to this destination and traveller"]
}}

Rules:
- "days" must contain exactly the number of days requested, in order.
- 3 to 5 activities per day, sorted by time, between 08:00 and 23:00. Include lunch and dinner as "food" activities.
- Day 1 is arrival (lighter, start after 11:00). The last day is departure (lighter, finish by 16:00) when the trip is longer than one day.
- Use REAL places that exist in the destination; group nearby places on the same day to reduce travel.
- Focus on the traveller's interests, but keep variety.
- Costs must be realistic for the budget level and the number of travellers.
- Respect the traveller's notes (e.g. children, dietary needs, mobility).
- "category" and "time" are always in English/ASCII exactly as specified.
"""


def user_prompt(req: TripRequest) -> str:
    lang_rule = (
        "Write every text field (titles, descriptions, tips) in Modern Standard Arabic. "
        "Keep place names in the \"location\" field in their common English/Latin spelling so maps can find them."
        if req.language == "ar"
        else "Write every text field in English."
    )
    payload = {
        "destination": req.destination,
        "numberOfDays": req.num_days,
        "startDate": req.start_date.isoformat(),
        "endDate": req.end_date.isoformat(),
        "travelers": req.travelers,
        "budget": f"{req.budget} — {BUDGET_GUIDE[req.budget]}",
        "interests": req.interests or ["culture", "food", "nature"],
        "notes": req.notes or "",
    }
    return f"Plan this trip:\n{json.dumps(payload, ensure_ascii=False, indent=2)}\n\n{lang_rule}"


def repair_prompt(error: str) -> str:
    return (
        "Your previous answer could not be used because: "
        f"{error}\nReturn the corrected, complete JSON object only."
    )
