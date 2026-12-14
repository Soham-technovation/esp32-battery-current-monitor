# CareerPilot AI

CareerPilot AI is a local-first career intelligence application for discovering, assessing,
tracking and exporting internships and entry-level opportunities. It does not submit applications
and does not claim that a listing is verified without evidence.

## Run locally

```powershell
cd careerpilot
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
copy .env.example .env
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`.

SQLite is initialized automatically at `careerpilot/data/careerpilot.sqlite3`.

## Core workflow

1. Edit the student profile in the dashboard.
2. Add one or more approved RSS/Atom feeds or create a manually verified opportunity.
3. Review the official source and verify open status.
4. Filter and rank opportunities.
5. Export XLSX or CSV.
6. Mark `Applied` only after manual submission and confirmation.

## Environment

Copy `.env.example` to `.env`. `CAREERPILOT_DATABASE` overrides the SQLite path.
`CAREERPILOT_FEEDS` is reserved for a deployment wrapper that registers opt-in feeds.
No API key or LLM is required for the baseline rule engine.

## Scheduled discovery and reports

The report endpoint is `GET /api/reports/daily`. For Windows Task Scheduler or cron, invoke it
at 08:00 IST and preserve the returned JSON or extend the notification adapter.

Example Windows PowerShell action:

```powershell
Invoke-RestMethod "http://127.0.0.1:8000/api/reports/daily"
```

Register feeds from the dashboard or with `POST /api/discovery/sources`, then schedule
`python scripts/run_scheduled_cycle.py` at 08:00 IST. The cycle runs every enabled source,
generates the report and dispatches configured in-app/email/Telegram notifications.

Recommended production setup: hosted FastAPI, managed PostgreSQL, object storage for resumes,
and a signed job scheduler. External discovery must comply with each source's robots policy,
terms and rate limits.
