# CareerPilot API

Base URL: `http://127.0.0.1:8000`

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/profile` | Read the editable student profile |
| `PUT` | `/api/profile` | Replace profile fields |
| `GET` | `/api/dashboard` | KPI and chart data |
| `GET` | `/api/opportunities` | Filter opportunities |
| `POST` | `/api/opportunities` | Add a manually reviewed opportunity |
| `GET` | `/api/opportunities/{id}` | Opportunity detail |
| `PATCH` | `/api/opportunities/{id}/application` | Update pipeline status |
| `POST` | `/api/discovery/feed?name=&url=` | Import an allowed HTTPS RSS/Atom feed |
| `POST` | `/api/discovery/sources` | Register an enabled HTTPS discovery source |
| `GET` | `/api/discovery/sources` | List discovery sources |
| `POST` | `/api/discovery/run-all` | Run all enabled discovery sources |
| `GET` | `/api/opportunities/{id}/materials` | Generate matching resume/material drafts |
| `GET` | `/api/opportunities/{id}/materials/tailored-resume.txt` | Download a complete application draft |
| `PATCH` | `/api/opportunities/{id}/verification` | Record open/closed status with evidence |
| `GET` | `/api/applications` | Application pipeline records |
| `GET` | `/api/notifications/in-app` | Read in-app notifications |
| `POST` | `/api/notifications/dispatch` | Dispatch configured in-app/email/Telegram notifications |
| `GET` | `/api/reports/daily` | Generate/store the daily report |
| `GET` | `/api/deadlines?days=7` | Upcoming deadlines |
| `POST` | `/api/resumes` | Upload PDF/DOCX resume |
| `GET` | `/api/resumes` | Resume metadata |
| `GET` | `/api/export/xlsx` | Download tracker workbook |
| `GET` | `/api/export/csv` | Download filtered CSV |
| `POST` | `/api/import/xlsx` | Import ALL OPPORTUNITIES worksheet |

## Application confirmation

An opportunity cannot be moved to `Applied` without `confirmation_received: true`.
This is a deliberate manual confirmation gate.

## Feed safety

Feeds must use public HTTPS hosts. Credentials, private-network targets and feeds over 2 MB are
rejected. Imported feed entries are created with `needs_verification` status and source class C.
