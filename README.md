# ShiftCheck

ShiftCheck helps Chloe Nguyen, a nursing student and competitive swimmer with a part-time job, review work shifts that may clash with swimming or school. It brings notifications and a sample calendar together, identifies conflicts, and drafts a message to her manager Dana for review.

The app uses fictional sample data. It never sends messages or changes a real calendar.

## How it works

The Streamlit frontend sends notifications to a FastAPI backend. AI extracts confirmed shift changes; Python applies sufficiently clear changes to a fresh in-memory copy of the sample calendar and finds clashes. Required commitments make a clash high priority; clashes only with optional commitments are low priority. The app drafts a message for upcoming high-priority clashes, checks it, and lets Chloe review the result.

```mermaid
flowchart TD
    A[Notifications] --> B[AI: extract shift changes]
    B --> C[Apply changes to in-memory calendar]
    C --> D[Python: detect clashes, 30-minute travel buffer, high/low priority]
    D --> E[AI: draft message to Dana]
    E --> F[Python: facts check, then AI check]
    F --> G[Results: edit, check, copy]
```

## Quick start

Create a free OpenRouter account and an API key at [OpenRouter API keys](https://openrouter.ai/keys). The default models are free-tier models. Analyze makes fresh AI requests and needs a key.

### Docker Compose

Install Docker Desktop or Docker Engine with Compose. From the project root:

```bash
cp .env.example .env
```

Add your key as `OPENROUTER_API_KEY` in `.env`, then run:

```bash
docker compose up --build
```

Open the frontend at [http://localhost:8501](http://localhost:8501) and the API documentation at [http://localhost:8000/docs](http://localhost:8000/docs). Stop with Ctrl+C, then run `docker compose down`. The `ai_cache` volume is retained.

### Without Docker

Use Python 3.11 or later. From the project root, create `.env` as above and add your key, then install the dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

Start the backend in one terminal, from the project root:

```bash
source .venv/bin/activate
cd be
python -m uvicorn app.main:app --reload
```

Start the frontend in a second terminal, from the project root:

```bash
source .venv/bin/activate
cd fe
python -m streamlit run streamlit_app.py
```

Use the same URLs as above. The frontend defaults to `http://127.0.0.1:8000` for the backend.

## Using the app

Choose **Sample data** or upload a JSON file in **Your data**. An upload contains notifications only; the calendar always comes from `data/calendar.ics`. The minimum shape is:

```json
{
  "notifications": [
    {
      "id": "shift-101",
      "source": "ShiftPal",
      "sender": "ShiftPal",
      "received_at": "2026-10-22T10:00:00-03:00",
      "text": "New shift: Oct 25, 10:00 AM to 4:00 PM."
    }
  ]
}
```

`received_at` must be an ISO 8601 timestamp with a timezone. Use fictional data when testing.

- **Notifications** shows the selected messages.
- **Calendar** shows the sample calendar, then the in-memory calendar from the latest analysis.
- Select **Analyze notifications** to extract changes, find clashes and prepare a draft. This can take a few minutes because it makes fresh AI calls.
- **Results** shows the clashes, updates, notification details and draft. Review and edit the message, select **Check edited message**, then use **Copy message**. Each analysis starts again from the sample calendar.

## Configuration

Set these variables in `.env` at the project root:

| Variable | Purpose and default |
| --- | --- |
| `OPENROUTER_API_KEY` | OpenRouter key; required for fresh AI calls. |
| `CACHE_MODE` | AI cache mode: `readwrite` (default), `readonly`, or `off`. The frontend uses `off` for analysis and draft checks. |
| `CACHE_DIR` | Cache directory; default `var/cache`, relative to the project root. Compose overrides it with `/app/var/cache`. |
| `JEV_MODEL` | Decisions model; default `perplexity/pplx-decider-flash-v1.3:free`. |
| `CHAT_MODEL` | Chat model; default `nvidia/nemotron-3-ultra-550b-a55b:free`. |
| `BE_PORT` | Compose host port for the backend; default `8000`. |
| `FE_PORT` | Compose host port for the frontend; default `8501`. |

Outside Compose, `SHIFTCHECK_API_URL` can set the frontend's backend URL; it can also be changed in the sidebar. If Compose ports are changed, use the corresponding host ports in the URLs above.

## API

The interactive Swagger documentation is at [http://localhost:8000/docs](http://localhost:8000/docs).

| Method and endpoint | Purpose |
| --- | --- |
| `GET /health` | Check backend health. |
| `POST /api/calendar/load_event` | Load sample calendar events. |
| `GET /api/calendar/conflicts` | Find calendar clashes; `buffer_minutes` defaults to 30. |
| `POST /api/notifications/analyze` | Classify notifications using AI. |
| `POST /api/review` | Extract changes, find upcoming clashes and prepare a draft. |
| `POST /api/review/draft/check` | Check an edited draft against the calendar and notifications. |
| `POST /api/review/matches` | Match previously classified notifications to calendar events. |

## Tests

From the project root, after installing the development dependencies:

```bash
python -m pytest -q
```

Tests cover backend services and endpoints, calendar conflicts, validation, cache and retry behavior, and the Streamlit interface; AI calls are mocked.

## Project structure

```text
be/    FastAPI backend, services, AI client and backend tests
fe/    Streamlit frontend and frontend tests
data/  Fictional notifications and sample calendar
docs/  Project documents
```

The root also contains `docker-compose.yml`, `.env.example`, `requirements-dev.txt`, and `pytest.ini`. The previous Vietnamese README is available in [README.vi.md](README.vi.md).

## Limits

- The app is a fictional-data demo and does not connect to a real calendar or send messages.
- The fixed demo time is 23 October 2026 at 09:00, set by `DEMO_NOW` in `be/app/core/config.py`; it is used to determine upcoming conflicts.
- Times are displayed in `America/Halifax`.
- Free models can be slow or rate-limited, and AI results need review.
