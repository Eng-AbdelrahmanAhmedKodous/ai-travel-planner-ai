# 🤖 AI Travel Planner — AI Service (Python)

The AI part of graduation project **F27_704**. A small **FastAPI** service that turns the user's trip preferences into a day-by-day itinerary using a Large Language Model.

## How it works

```
React frontend ──► NestJS backend ──► AI service (this) ──► LLM (Groq / Gemini / OpenAI)
                                           │
                                           └──► OpenStreetMap (optional coordinates)
```

1. Receives a `TripRequest` (destination, dates, travelers, budget, interests, notes, language).
2. Builds a prompt (`app/prompts.py`) asking the model for **strict JSON**.
3. Parses and **validates** the answer (`app/llm_planner.py`): correct number of days, valid times, known categories, non-negative costs. If the answer is invalid, it sends the error back to the model and **retries**.
4. Computes dates and the **total cost in code** (`app/pricing.py`) — LLMs are bad at arithmetic.
5. Returns a `Trip` in exactly the shape the frontend expects (`src/types.ts`).
6. If there is no API key or the AI fails, it uses the **offline planner** (`app/mock_planner.py`) so the demo never breaks.

## Run

**Windows:** double-click `start-ai.bat` — it creates the venv, installs packages the first time, and starts the server.

Manually:
```bash
python -m venv .venv
.venv\Scripts\activate          # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # Linux/Mac: cp
uvicorn app.main:app --reload --port 8000
```

Open **http://localhost:8000/docs** to try the API from the browser (Swagger UI).

## Enable the real AI (free)

1. Create a free key at **https://console.groq.com/keys**
2. Put it in `.env`:  `LLM_API_KEY=gsk_...`
3. Restart the service. `GET /health` should show `"mode": "llm"`.

Any OpenAI-compatible provider works by changing `LLM_BASE_URL` and `LLM_MODEL` (see `.env.example` for Gemini and OpenAI).
Without a key the service runs in `"mode": "mock"` (offline planner).

## API

| Method | Path | Description |
|---|---|---|
| GET | `/health` | `{ status, mode: "llm" \| "mock", model }` |
| POST | `/ai/generate-trip` | Body: `TripRequest` → returns `Trip` |

Example body:
```json
{
  "destination": "Istanbul, Türkiye",
  "startDate": "2027-04-10",
  "endDate": "2027-04-13",
  "travelers": 2,
  "budget": "medium",
  "interests": ["culture", "food"],
  "notes": "vegetarian",
  "language": "ar"
}
```
Errors: `422` invalid input (e.g. end date before start, more than 14 days), `502` AI failed and `FALLBACK_TO_MOCK=false`.

### For the NestJS team
In `POST /api/trips/generate`: forward the body to `http://localhost:8000/ai/generate-trip`, save the returned `Trip` in PostgreSQL with the user's id, and return it to the frontend. The `id` can be replaced by the database id.

## Tests

```bash
python -m pytest -q
```
Covers input validation, JSON parsing/cleaning, retry on bad answers, Arabic prompts, fallback, and the HTTP API — **without calling a real AI** (a fake client plays back answers).

## Files

```
app/
  main.py          FastAPI app & endpoints
  schemas.py       Pydantic models (TripRequest, Trip, ...) — camelCase JSON
  prompts.py       System & user prompts
  llm_planner.py   LLM call, JSON parsing, validation, retry
  mock_planner.py  Offline planner (English & Arabic)
  pricing.py       Cost calculation
  places.py        Optional OpenStreetMap coordinates
  service.py       Chooses LLM or offline, handles fallback
  config.py        Settings from .env
tests/             pytest tests
```

## Related repositories

- Frontend: [ai-travel-planner-frontend](https://github.com/Eng-AbdelrahmanAhmedKodous/ai-travel-planner-frontend)
- ML model API: [travel-ml-project](https://github.com/Eng-AbdelrahmanAhmedKodous/travel-ml-project)
