# ShiftCheck

**Catches the work shifts that clash with swimming and school, and drafts the message to the manager.**

[Live app](https://shiftcheck-nhan.azurewebsites.net) | [Demo video](DEMO_VIDEO_URL) | [Source](https://github.com/nhanvu0901/shiftkey)

![ShiftCheck Results screen: three shifts to adjust, three updates applied, message ready, and the first clashes listed](docs/images/results-view.png)

The app uses fictional sample data. It never sends messages or changes a real calendar. The first analysis on the live app can take three to four minutes because it makes fresh AI calls on free models.

## The problem

Chloe Nguyen is a second-year nursing student and a competitive swimmer. She also works 12 to 16 hours a week as a cashier at Harbour Foods to pay rent. Training, meets, classes and shifts all compete for the same hours.

The friction point is not the calendar. It is the messages. A shift change from the work app, a bus time from the coach and a deadline from the placement office all arrive on one phone, mixed with personal messages and social notifications. One missed update can mean a shift that overlaps a swim meet or a lab, and an awkward conversation with her manager, Dana, at the last minute.

## The solution

ShiftCheck reads Chloe's notifications and her calendar together, works out which shifts now clash with swimming or school, and drafts a message to Dana that Chloe can edit and send herself.

![The Notifications view with the sample messages from work, the swim team, school and friends](docs/images/notifications-view.png)

What it does:

- Reads each notification and picks out shift changes that are actually confirmed: a moved shift, a new shift, or a shift someone else now covers.
- Ignores requests, offers, declined swaps, personal messages and anything unclear. Unclear updates are flagged for Chloe to review instead of guessed.
- Checks the updated schedule for clashes with a 30-minute travel buffer. A clash with a required commitment is high priority; a clash with only an optional one, such as a study group, is low priority.
- Drafts a polite message to Dana about the upcoming high-priority clashes, checks it for wrong dates and times, and lets Chloe edit, re-check and copy it.

What it does not do:

- It does not send messages. Chloe copies the draft and sends it herself.
- It does not change a real calendar. The updated calendar exists only in memory during one analysis.
- It does not connect to real accounts. The sample data is fictional.
- It does not replace her judgement. AI output needs review, and the screen shows the checks and any issues.

## Before and after

| | Without ShiftCheck | With ShiftCheck |
| --- | --- | --- |
| Finding changes | Scrolls through 12 messages from work, the team, school and friends to spot the ones that matter. | Selects Analyze notifications. The confirmed changes are listed with the message each came from. |
| Checking the calendar | Compares each shift by hand against practice, classes and meets, including travel time. | Clashes are listed by date and priority, with the commitment each shift conflicts with. |
| Telling Dana | Writes a message from memory and may get a date wrong, or ask about a shift that has already been covered. | Starts from a draft built from the current shifts, checks it, edits it and copies it. |
| Risk | A missed update shows up on the day. | Clashes are visible days ahead. |

In the sample data, the raw calendar has 5 high-priority clashes. After the notifications are applied (one shift covered, one moved, one added), 3 upcoming high-priority clashes remain, and the draft asks Dana about those three.

## Impact

Students with part-time jobs and a demanding schedule often keep their commitments straight in their heads and across several apps. Missing one message can cost them a training session, a class or a shift. ShiftCheck shows that this review can be done in one place, with a person still in charge of what gets sent.

The people who benefit are the student, who spends less time cross-checking and has a better chance of catching a clash early, and the manager, who gets a clear, accurate request instead of a last-minute surprise. The same approach could apply to anyone who juggles shift work with fixed commitments, though I have only built and tested it on the sample data. I have no usage numbers, because there are no real users yet.

## My role and skills

I built ShiftCheck as a solo student project. I used AI coding assistants for parts of the code, the documents and the deployment, and reviewed and tested what they produced.

Functional work:

- Wrote the persona for Chloe and the project work plan, including scope and what is out of scope.
- Defined the rules: what counts as a confirmed change, the 30-minute travel buffer, and high versus low priority.
- Reworked the plan as I learned from testing. For example, I stopped filtering notifications by source because a useful update can come from an unexpected sender, and I reworked the interface into Notifications, Calendar and Results views.

Technical work:

- Backend in Python with FastAPI, and a Streamlit frontend.
- Prompt design for extracting shift changes and drafting the message, with instructions that treat notification text as data and not as commands.
- A two-step draft check: Python verifies dates and shift times first, then an AI model checks the wording.
- 148 automated tests with the AI mocked, covering services, endpoints, clash detection, validation, cache and retry behavior, and the interface.
- Deployment to Azure App Service, with the frontend and backend in one app.

## How it works

Inputs are a calendar file and a set of notifications. Results are the shift updates, the clashes, a message to Dana, and the original notifications for review.

![Inputs and outputs](docs/images/inputs-outputs.png)

Python does the calendar work, so clash detection does not depend on the AI. AI is used to read messages and write and check the draft.

![Architecture: Streamlit frontend, FastAPI backend, OpenRouter models and disk cache](docs/images/architecture.png)

When Chloe selects Analyze notifications, the backend reads the notifications in the order they arrived, applies only changes that are clear enough to a fresh in-memory copy of the calendar, finds clashes, then drafts and checks the message.

![Analysis flow](docs/images/analysis-flow.png)

The app uses free OpenRouter models, which can be slow or rate-limited. The demo script is in [docs/Demo_Script.md](docs/Demo_Script.md).

## For developers

The sections below cover running the project locally, configuration, the API and tests.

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

## Deployment

The live app runs on Azure App Service (B1, Belgium Central) as a single app. `startup.sh` starts the FastAPI backend on `127.0.0.1:8001` and then Streamlit on port 8000, which is the port App Service serves. The root `requirements.txt` only includes `be/requirements.txt` and `fe/requirements.txt`, so one install covers both. The app sets `SHIFTCHECK_CACHE_MODE=readwrite`, so AI responses for the sample data are cached on the server. The first analysis takes about three to four minutes; later runs on the same data are faster.

## Limits

- The app is a fictional-data demo and does not connect to a real calendar or send messages.
- The fixed demo time is 23 October 2026 at 09:00, set by `DEMO_NOW` in `be/app/core/config.py`; it is used to determine upcoming conflicts.
- Times are displayed in `America/Halifax`.
- Free models can be slow or rate-limited, and AI results need review.
