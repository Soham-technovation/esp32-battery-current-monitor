import json
import os
import smtplib
import ssl
import urllib.error
import urllib.request
from datetime import datetime, timezone
from email.message import EmailMessage
from hashlib import sha256
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from .database import initialize, connect, log_event
from .export import create_workbook, create_csv, records
from .ingestion import ingest_feed
from .matching import evaluate, UNKNOWN
from .reports import build_daily_report, upcoming_deadlines


ROOT = Path(__file__).resolve().parents[1]
RESUMES = ROOT / "data" / "resumes"
initialize()
RESUMES.mkdir(parents=True, exist_ok=True)

app = FastAPI(
    title="CareerPilot AI",
    version="1.0.0",
    description="Personal internship and entry-level opportunity intelligence system.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost", "http://127.0.0.1"],
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["*"],
)


@app.on_event("startup")
def register_configured_feeds():
    configured = os.environ.get("CAREERPILOT_FEEDS", "[]")
    try:
        feeds = json.loads(configured)
    except json.JSONDecodeError:
        feeds = []
    if not isinstance(feeds, list):
        feeds = []
    now = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        for feed in feeds:
            if not isinstance(feed, dict):
                continue
            name = str(feed.get("name", "Configured feed")).strip() or "Configured feed"
            url = str(feed.get("url", "")).strip()
            if not url.startswith("https://"):
                continue
            db.execute(
                "INSERT OR IGNORE INTO sources (name, url, enabled, created_at) VALUES (?, ?, 1, ?)",
                (name, url, now),
            )


class ProfileUpdate(BaseModel):
    data: dict[str, Any]


class OpportunityCreate(BaseModel):
    title: str
    company: str
    official_url: str
    source_url: str | None = None
    category: str = "Not specified"
    classification: str = "Not specified"
    employment_type: str = "Not specified"
    description: str = "Not specified"
    required_degree: str = "Not specified"
    eligible_branches: list[str] = Field(default_factory=list)
    eligible_graduation_years: list[int] = Field(default_factory=list)
    minimum_academic_score: float | None = None
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    experience_requirements: str = "Not specified"
    location: str = "Not specified"
    work_mode: str = "Not specified"
    duration: str = "Not specified"
    stipend: str = "Not specified"
    salary: str = "Not specified"
    opening_date: str = "Not specified"
    deadline: str = "Not specified"
    recruiter_contact: str = "Not specified"
    status: str = "needs_verification"
    source_reliability: str = "C"
    source_evidence: str = "Not provided"


class VerificationUpdate(BaseModel):
    status: str
    evidence_url: str
    source_reliability: str = "C"
    verifier_note: str = "No verifier note supplied"


class ApplicationUpdate(BaseModel):
    status: str
    date_applied: str | None = None
    resume_used: str | None = None
    cover_letter: str | None = None
    application_id: str | None = None
    confirmation_received: bool | None = None
    follow_up_date: str | None = None
    interview_date: str | None = None
    outcome: str | None = None
    notes: str | None = None


@app.get("/", response_class=HTMLResponse)
def dashboard():
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    return HTMLResponse(html)


@app.get("/api/profile")
def get_profile():
    with connect() as db:
        row = db.execute("SELECT data_json, updated_at FROM profile WHERE id=1").fetchone()
    return {"profile": json.loads(row["data_json"]), "updated_at": row["updated_at"]}


@app.put("/api/profile")
def update_profile(payload: ProfileUpdate):
    now = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        db.execute(
            "INSERT OR REPLACE INTO profile (id, data_json, updated_at) VALUES (1, ?, ?)",
            (json.dumps(payload.data), now),
        )
        log_event(db, "update", "profile", "1", "Updated student profile.")
    return {"profile": payload.data, "updated_at": now}


@app.get("/api/dashboard")
def dashboard_data():
    all_items = records()
    open_items = [item for item in all_items if item.get("status") == "open"]
    eligible = [item for item in open_items if item["eligibility"] in {"GREEN", "YELLOW"}]
    high = [item for item in eligible if item["match_score"] >= 75]
    paid = [
        item for item in open_items
        if item.get("stipend") not in {UNKNOWN, "Unpaid", "", None}
    ]
    with connect() as db:
        submitted = db.execute(
            "SELECT COUNT(*) FROM applications WHERE status='Applied'"
        ).fetchone()[0]
        fresh = db.execute(
            "SELECT COUNT(*) FROM opportunities WHERE date_found=?",
            (datetime.now(timezone.utc).date().isoformat(),),
        ).fetchone()[0]
    companies: dict[str, int] = {}
    locations: dict[str, int] = {}
    classifications: dict[str, int] = {}
    compensation: dict[str, int] = {"Paid": 0, "Unpaid/Not specified": 0}
    for item in all_items:
        companies[item["company"]] = companies.get(item["company"], 0) + 1
        location = item.get("location", UNKNOWN)
        locations[location] = locations.get(location, 0) + 1
        classification = item.get("classification", UNKNOWN)
        classifications[classification] = classifications.get(classification, 0) + 1
        if item.get("stipend") not in {UNKNOWN, "Unpaid", "", None}:
            compensation["Paid"] += 1
        else:
            compensation["Unpaid/Not specified"] += 1
    return {
        "kpis": {
            "total": len(all_items),
            "new_today": fresh,
            "currently_open": len(open_items),
            "eligible": len(eligible),
            "high_match": len(high),
            "paid_internships": sum(
                1 for item in paid if item.get("classification") == "Internship"
            ),
            "applications_submitted": submitted,
            "upcoming_deadlines": len(upcoming_deadlines(7)),
        },
        "charts": {
            "companies": [{"name": k, "value": v} for k, v in companies.items()],
            "locations": [{"name": k, "value": v} for k, v in locations.items()],
            "classifications": [{"name": k, "value": v} for k, v in classifications.items()],
            "compensation": [{"name": k, "value": v} for k, v in compensation.items()],
        },
        "top_opportunities": sorted(all_items, key=lambda item: item["match_score"], reverse=True)[:10],
    }


@app.get("/api/opportunities")
def list_opportunities(
    search: str | None = None,
    status: str | None = None,
    eligibility: str | None = None,
):
    return {"opportunities": records({"search": search, "status": status, "eligibility": eligibility})}


@app.post("/api/opportunities")
def create_opportunity(payload: OpportunityCreate):
    from urllib.parse import urlparse
    for label, url in (("official_url", payload.official_url), ("source_url", payload.source_url)):
        if url and urlparse(url).scheme not in {"http", "https"}:
            raise HTTPException(status_code=400, detail=f"{label} must use HTTP or HTTPS.")
    if payload.status == "open" and payload.source_evidence in {"", "Not provided"}:
        raise HTTPException(
            status_code=400,
            detail="An open listing requires source evidence. Use needs_verification until evidence is recorded.",
        )
    details = payload.model_dump()
    details.update({
        "source_name": "Manual verified entry",
        "source_url": payload.source_url or payload.official_url,
        "nationality_restriction": UNKNOWN,
        "missing_skills": [],
        "recommended_resume": "Not specified",
        "ai_notes": "Manually entered opportunity. Verification evidence must be reviewed.",
    })
    fingerprint = sha256(payload.official_url.rstrip("/").lower().encode("utf-8")).hexdigest()
    with connect() as db:
        if db.execute("SELECT 1 FROM opportunities WHERE fingerprint=?", (fingerprint,)).fetchone():
            raise HTTPException(status_code=409, detail="An opportunity with this official URL already exists.")
        profile = json.loads(db.execute("SELECT data_json FROM profile WHERE id=1").fetchone()["data_json"])
        label, reason, score, notes, missing = evaluate(details, profile)
        details["missing_skills"] = missing
        details["ai_notes"] = notes
        opportunity_id = str(uuid4())
        db.execute(
            """INSERT INTO opportunities
               (id, fingerprint, title, company, status, date_found, last_verified,
                source_reliability, details_json, eligibility, eligibility_reason,
                match_score, match_notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                opportunity_id, fingerprint, payload.title, payload.company, payload.status,
                datetime.now(timezone.utc).date().isoformat(),
                datetime.now(timezone.utc).isoformat(), payload.source_reliability,
                json.dumps(details), label, reason, score, notes,
            ),
        )
        db.execute(
            "INSERT INTO applications (id, opportunity_id, status, updated_at) VALUES (?, ?, 'Discovered', ?)",
            (str(uuid4()), opportunity_id, datetime.now(timezone.utc).isoformat()),
        )
        log_event(db, "create", "opportunity", opportunity_id, f"Created {payload.company} - {payload.title}")
    return {"id": opportunity_id}


@app.get("/api/opportunities/{opportunity_id}")
def get_opportunity(opportunity_id: str):
    with connect() as db:
        row = db.execute("SELECT * FROM opportunities WHERE id=?", (opportunity_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Opportunity not found.")
        application = db.execute(
            "SELECT * FROM applications WHERE opportunity_id=?", (opportunity_id,)
        ).fetchone()
    details = json.loads(row["details_json"])
    result = dict(details)
    result.update({
        "id": row["id"], "company": row["company"], "title": row["title"],
        "date_found": row["date_found"], "eligibility": row["eligibility"],
        "eligibility_reason": row["eligibility_reason"], "match_score": row["match_score"],
        "match_notes": row["match_notes"], "last_verified": row["last_verified"] or "Not specified",
        "source_reliability": row["source_reliability"],
        "application": dict(application) if application else None,
    })
    return result


@app.patch("/api/opportunities/{opportunity_id}/verification")
def verify_opportunity(opportunity_id: str, payload: VerificationUpdate):
    allowed_statuses = {"open", "closed", "expired", "needs_verification"}
    if payload.status not in allowed_statuses:
        raise HTTPException(status_code=400, detail="Invalid verification status.")
    if not payload.evidence_url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="Evidence URL must use HTTP or HTTPS.")
    if payload.status == "open" and not payload.evidence_url:
        raise HTTPException(status_code=400, detail="Open status requires an evidence URL.")
    now = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        row = db.execute("SELECT details_json FROM opportunities WHERE id=?", (opportunity_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Opportunity not found.")
        details = json.loads(row["details_json"])
        details["status"] = payload.status
        details["source_evidence"] = payload.evidence_url
        details["verification_note"] = payload.verifier_note
        db.execute(
            """UPDATE opportunities
               SET status=?, last_verified=?, source_reliability=?, details_json=?
               WHERE id=?""",
            (payload.status, now, payload.source_reliability, json.dumps(details), opportunity_id),
        )
        log_event(
            db, "verify", "opportunity", opportunity_id,
            f"Status set to {payload.status}; evidence: {payload.evidence_url}",
        )
    return {"status": payload.status, "last_verified": now, "evidence_url": payload.evidence_url}


@app.get("/api/opportunities/{opportunity_id}/materials")
def application_materials(opportunity_id: str, resume_id: str | None = None):
    with connect() as db:
        row = db.execute("SELECT * FROM opportunities WHERE id=?", (opportunity_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Opportunity not found.")
        profile_row = db.execute("SELECT data_json FROM profile WHERE id=1").fetchone()
        resume_row = None
        if resume_id:
            resume_row = db.execute(
                "SELECT original_name, category, text_content FROM resumes WHERE id=?",
                (resume_id,),
            ).fetchone()
        if not resume_row:
            resume_rows = db.execute(
                "SELECT id, original_name, category, text_content FROM resumes"
            ).fetchall()
            opportunity = json.loads(row["details_json"])
            required = opportunity.get("required_skills", [])
            category_hint = " ".join([
                str(opportunity.get("category", "")),
                str(opportunity.get("title", "")),
                str(opportunity.get("description", "")),
            ]).casefold()
            best_row = None
            best_score = -1
            category_preferences = [
                ("RF and Antenna Engineering", ("rf", "antenna", "microwave", "hfss", "cst")),
                ("Core ECE and Embedded Systems", ("embedded", "ece", "microcontroller", "hardware", "firmware")),
                ("FPGA and Digital Design", ("fpga", "verilog", "rtl", "digital", "asic")),
                ("Software Engineering", ("software", "backend", "python", "c++", "rust")),
                ("AI/ML and Data Science", ("ai", "ml", "data", "tensorflow", "computer vision")),
                ("Data Centre Operations", ("data centre", "datacenter", "infrastructure", "operations")),
            ]
            for candidate in resume_rows:
                text = (candidate["text_content"] or "").casefold()
                score = sum(2 for skill in required if skill.casefold() in text)
                for category, hints in category_preferences:
                    if candidate["category"] == category and any(hint in category_hint for hint in hints):
                        score += 5
                if score > best_score:
                    best_score = score
                    best_row = candidate
            if best_row:
                resume_row = best_row
    profile = json.loads(profile_row["data_json"])
    opportunity = json.loads(row["details_json"])
    if resume_row:
        resume_text = resume_row["text_content"]
        resume_name = resume_row["original_name"]
        resume_category = resume_row["category"]
    else:
        resume_text = ""
        resume_name = "Not specified"
        resume_category = "Not specified"
    profile_skills = {s.casefold() for s in profile.get("skills", [])}
    required = opportunity.get("required_skills", [])
    matched = [skill for skill in required if any(skill.casefold() in existing or existing in skill.casefold() for existing in profile_skills)]
    missing = [skill for skill in required if skill not in matched]
    resume_skills = {skill.strip().casefold() for skill in resume_text.replace("\n", ",").split(",") if skill.strip()} if resume_text else set()
    resume_matched = [skill for skill in required if any(skill.casefold() in existing or existing in skill for existing in resume_skills)]
    tailored_text = "\n".join([
        f"CAREERPILOT AI - TAILORED APPLICATION NOTE",
        f"Candidate: {profile['name']}",
        f"Education: {profile['degree']} {profile['branch']}",
        f"Institute: {profile['institution']}",
        f"Target: {opportunity['title']} at {opportunity['company']}",
        "",
        "PROFILE-TRUE SKILLS TO EMPHASIZE:",
        *[f"- {skill}" for skill in matched],
        "",
        "SKILL GAPS - DO NOT PRESENT AS EXPERIENCE:",
        *([f"- {skill}" for skill in missing] or ["- No explicit gap identified"]),
        "",
        "RESUME REVIEW:",
        f"- Selected original: {resume_name}",
        f"- Selected category: {resume_category}",
        f"- Required skills visibly found in resume text: {', '.join(resume_matched) or 'None identified'}",
        "",
        "HUMAN REVIEW REQUIRED:",
        "This note is not a rewritten resume and does not invent qualifications, projects, marks or experience.",
    ])
    cover_letter = "\n".join([
        f"Dear Hiring Team,",
        "",
        f"I am a third-year {profile['branch']} B.Tech student at {profile['institution']}, "
        f"expected to graduate in {profile['graduation_year']}.",
        f"I am applying for {opportunity['title']} at {opportunity['company']}.",
        "",
        f"My profile includes: {', '.join(matched[:8]) or 'No direct skill match identified'}.",
        "",
        "Please treat the remaining listed requirements as areas for further qualification review.",
        "",
        f"Official application/source: {opportunity.get('official_url', 'Not specified')}",
        "",
        "Sincerely,",
        profile["name"],
    ])
    recruiter_email = "\n".join([
        f"Subject: Application enquiry - {opportunity['title']} - {profile['name']}",
        "",
        f"Dear {opportunity.get('recruiter_contact', 'Hiring Team')},",
        "",
        f"I am interested in the {opportunity['title']} opportunity at {opportunity['company']} "
        f"and have reviewed the official listing.",
        "",
        f"My relevant profile skills include: {', '.join(matched[:8]) or 'None identified from stated requirements'}.",
        "",
        "I would appreciate confirmation about the application process and eligibility requirements.",
        "",
        "Sincerely,",
        profile["name"],
        f"{profile['institution']} | {profile['branch']} | Graduating {profile['graduation_year']}",
    ])
    return {
        "recommended_resume": resume_name,
        "missing_skills": missing,
        "tailored_application_note": tailored_text,
        "cover_letter": cover_letter,
        "recruiter_email": recruiter_email,
        "disclaimer": "Draft only. A person must review and edit before use. No qualifications were invented.",
    }


@app.get("/api/opportunities/{opportunity_id}/materials/tailored-resume.txt")
def download_tailored_application_note(opportunity_id: str, resume_id: str | None = None):
    materials = application_materials(opportunity_id, resume_id)
    text = "\n\n".join([
        materials["tailored_application_note"],
        "COVER LETTER DRAFT",
        materials["cover_letter"],
        "RECRUITER EMAIL DRAFT",
        materials["recruiter_email"],
        "DISCLAIMER",
        materials["disclaimer"],
    ])
    return Response(
        content=text,
        media_type="text/plain",
        headers={
            "Content-Disposition":
            f'attachment; filename="CareerPilot_Tailored_Application_{opportunity_id[:8]}.txt"',
        },
    )


@app.patch("/api/opportunities/{opportunity_id}/application")
def update_application(opportunity_id: str, payload: ApplicationUpdate):
    allowed = {"Discovered", "Verified", "Eligibility Checked", "Shortlisted", "Materials Prepared",
               "Ready to Apply", "Applied", "Assessment", "Interview", "Selected", "Rejected"}
    if payload.status not in allowed:
        raise HTTPException(status_code=400, detail=f"Status must be one of: {', '.join(sorted(allowed))}")
    if payload.status == "Applied" and payload.confirmation_received is not True:
        raise HTTPException(status_code=400, detail="Manual confirmation is required before marking an application as Applied.")
    fields = {
        "status": payload.status,
        "date_applied": payload.date_applied,
        "resume_used": payload.resume_used,
        "cover_letter": payload.cover_letter,
        "application_id": payload.application_id,
        "confirmation_received": payload.confirmation_received,
        "follow_up_date": payload.follow_up_date,
        "interview_date": payload.interview_date,
        "outcome": payload.outcome,
        "notes": payload.notes,
    }
    with connect() as db:
        exists = db.execute("SELECT 1 FROM applications WHERE opportunity_id=?", (opportunity_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Application record not found.")
        updates = []
        values = []
        for key, value in fields.items():
            if value is not None:
                updates.append(f"{key}=?")
                values.append(1 if key == "confirmation_received" and value is True else (0 if key == "confirmation_received" else value))
        updates.append("updated_at=?")
        values.append(datetime.now(timezone.utc).isoformat())
        values.append(opportunity_id)
        db.execute(f"UPDATE applications SET {', '.join(updates)} WHERE opportunity_id=?", values)
        log_event(db, "update", "application", opportunity_id, f"Changed application status to {payload.status}")
    return {"status": payload.status}


@app.post("/api/discovery/feed")
def discovery_feed(name: str, url: str):
    try:
        return ingest_feed(name, url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class DiscoverySourceCreate(BaseModel):
    name: str
    url: str
    enabled: bool = True


@app.post("/api/discovery/sources")
def create_discovery_source(payload: DiscoverySourceCreate):
    from urllib.parse import urlparse
    if urlparse(payload.url).scheme != "https":
        raise HTTPException(status_code=400, detail="Discovery source URLs must use HTTPS.")
    now = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        db.execute(
            "INSERT OR REPLACE INTO sources (name, url, enabled, created_at) "
            "VALUES (?, ?, ?, COALESCE((SELECT created_at FROM sources WHERE url=?), ?))",
            (payload.name, payload.url, 1 if payload.enabled else 0, payload.url, now),
        )
    return {"name": payload.name, "url": payload.url, "enabled": payload.enabled}


@app.get("/api/discovery/sources")
def list_discovery_sources():
    with connect() as db:
        rows = db.execute("SELECT id, name, url, enabled, created_at FROM sources ORDER BY name").fetchall()
    return {"sources": [dict(row) for row in rows]}


@app.post("/api/discovery/run-all")
def run_all_discovery_sources():
    with connect() as db:
        rows = db.execute("SELECT name, url FROM sources WHERE enabled=1").fetchall()
    results = []
    failures = []
    for row in rows:
        try:
            results.append({"source": row["name"], **ingest_feed(row["name"], row["url"])})
        except Exception as exc:
            failures.append({"source": row["name"], "error": str(exc)})
    return {"results": results, "failures": failures}


@app.get("/api/reports/daily")
def daily_report():
    return build_daily_report()


@app.get("/api/applications")
def applications():
    with connect() as db:
        rows = db.execute(
            """SELECT o.id AS opportunity_id, o.title, o.company, o.status AS listing_status,
                      o.eligibility, o.match_score, a.*
               FROM applications a JOIN opportunities o ON o.id=a.opportunity_id
               ORDER BY a.updated_at DESC"""
        ).fetchall()
    return {"applications": [dict(row) for row in rows]}


class NotificationSettings(BaseModel):
    daily_email: bool = False
    in_app: bool = True
    telegram: bool = False
    telegram_chat_id: str = "Not configured"
    deadline_reminders: bool = True
    high_match_alerts: bool = True
    status_reminders: bool = True
    frequency: str = "Daily"


@app.get("/api/notifications")
def get_notification_settings():
    with connect() as db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS notification_settings (
                   id INTEGER PRIMARY KEY CHECK (id = 1),
                   data_json TEXT NOT NULL,
                   updated_at TEXT NOT NULL
               )"""
        )
        row = db.execute("SELECT data_json FROM notification_settings WHERE id=1").fetchone()
    if row:
        return json.loads(row["data_json"])
    return NotificationSettings().model_dump()


@app.put("/api/notifications")
def update_notification_settings(payload: NotificationSettings):
    now = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS notification_settings (
                   id INTEGER PRIMARY KEY CHECK (id = 1),
                   data_json TEXT NOT NULL,
                   updated_at TEXT NOT NULL
               )"""
        )
        db.execute(
            "INSERT OR REPLACE INTO notification_settings (id, data_json, updated_at) VALUES (1, ?, ?)",
            (json.dumps(payload.model_dump()), now),
        )
        log_event(db, "update", "notification_settings", "1", "Updated notification preferences.")
    return payload.model_dump()


@app.get("/api/notifications/in-app")
def in_app_notifications():
    with connect() as db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS notifications (
                   id TEXT PRIMARY KEY, created_at TEXT NOT NULL, category TEXT NOT NULL,
                   title TEXT NOT NULL, message TEXT NOT NULL, read INTEGER NOT NULL DEFAULT 0
               )"""
        )
        rows = db.execute(
            "SELECT id, created_at, category, title, message, read "
            "FROM notifications ORDER BY created_at DESC LIMIT 100"
        ).fetchall()
    return {"notifications": [dict(row) for row in rows]}


@app.post("/api/notifications/dispatch")
def dispatch_notifications():
    settings = get_notification_settings()
    report = build_daily_report()
    deadlined = upcoming_deadlines(7)
    high_items = [
        item for item in records()
        if item["match_score"] >= 75
        and item["eligibility"] in {"GREEN", "YELLOW"}
        and item.get("status") == "open"
    ]
    delivered = []
    if settings.get("in_app"):
        now = datetime.now(timezone.utc).isoformat()
        with connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS notifications (
                       id TEXT PRIMARY KEY, created_at TEXT NOT NULL, category TEXT NOT NULL,
                       title TEXT NOT NULL, message TEXT NOT NULL, read INTEGER NOT NULL DEFAULT 0
                   )"""
            )
            notifications = []
            if settings.get("deadline_reminders") and deadlined:
                notifications.append(("Deadline", "Approaching deadlines",
                                     f"{len(deadlined)} opportunity deadline(s) are due within 7 days."))
            if settings.get("high_match_alerts") and high_items:
                notifications.append(("HighMatch", "High-priority opportunities",
                                     f"{len(high_items)} open opportunity/ies scored at least 75%."))
            notifications.append(("DailyReport", "CareerPilot daily report",
                                  f"{report['counts']['new_opportunities']} new opportunities; "
                                  f"{report['counts']['eligible_opportunities']} eligible."))
            for category, title, message in notifications:
                notification_id = str(uuid4())
                db.execute(
                    "INSERT INTO notifications (id, created_at, category, title, message) VALUES (?, ?, ?, ?, ?)",
                    (notification_id, now, category, title, message),
                )
            delivered.append("in_app")

    text = json.dumps(report, indent=2)
    smtp_host = os.environ.get("SMTP_HOST")
    smtp_from = os.environ.get("NOTIFY_EMAIL_FROM")
    smtp_to = os.environ.get("NOTIFY_EMAIL_TO")
    if settings.get("daily_email") and smtp_host and smtp_from and smtp_to:
        try:
            smtp_port = int(os.environ.get("SMTP_PORT", "587"))
            message = EmailMessage()
            message["Subject"] = f"CareerPilot Daily Report - {report['date']}"
            message["From"] = smtp_from
            message["To"] = smtp_to
            message.set_content(text)
            context = ssl.create_default_context()
            with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
                server.starttls(context=context)
                username = os.environ.get("SMTP_USERNAME")
                password = os.environ.get("SMTP_PASSWORD")
                if username:
                    server.login(username, password or "")
                server.send_message(message)
            delivered.append("email")
        except (OSError, smtplib.SMTPException) as exc:
            with connect() as db:
                log_event(db, "delivery_failed", "notification", "email", str(exc))

    telegram_token = os.environ.get("TELEGRAM_BOT_TOKEN")
    telegram_chat = os.environ.get("TELEGRAM_CHAT_ID")
    if settings.get("telegram") and telegram_token and telegram_chat:
        try:
            payload = json.dumps({
                "chat_id": telegram_chat,
                "text": (
                    f"CareerPilot Daily Report - {report['date']}\n"
                    f"New: {report['counts']['new_opportunities']}\n"
                    f"Eligible: {report['counts']['eligible_opportunities']}\n"
                    f"High priority: {report['counts']['high_priority']}\n"
                    f"Deadlines: {report['counts']['deadlines_approaching']}"
                ),
            }).encode("utf-8")
            request = urllib.request.Request(
                f"https://api.telegram.org/bot{telegram_token}/sendMessage",
                data=payload,
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(request, timeout=20) as response:
                if response.status != 200:
                    raise OSError(f"Telegram returned HTTP {response.status}")
            delivered.append("telegram")
        except (OSError, urllib.error.URLError) as exc:
            with connect() as db:
                log_event(db, "delivery_failed", "notification", "telegram", str(exc))
    return {
        "delivered": delivered,
        "skipped": ["email" if settings.get("daily_email") and not smtp_host else None,
                    "telegram" if settings.get("telegram") and not telegram_token else None],
    }


@app.get("/api/deadlines")
def deadlines(days: int = Query(default=7, ge=1, le=365)):
    return {"deadlines": upcoming_deadlines(days)}


@app.post("/api/resumes")
async def upload_resume(
    file: UploadFile = File(...),
    category: str = "Core ECE and Embedded Systems",
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="A resume file name is required.")
    suffix = Path(file.filename).suffix.casefold()
    if suffix not in {".pdf", ".docx"}:
        raise HTTPException(status_code=400, detail="Only PDF and DOCX resumes are supported.")
    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Resume exceeds the 10 MB limit.")
    resume_id = str(uuid4())
    stored_name = f"{resume_id}{suffix}"
    destination = RESUMES / stored_name
    destination.write_bytes(content)
    text = ""
    try:
        if suffix == ".pdf":
            from pypdf import PdfReader
            text = "\n".join(page.extract_text() or "" for page in PdfReader(destination).pages)
        else:
            from docx import Document
            document = Document(destination)
            text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    except Exception as exc:
        text = ""
        log_event_text = f"Resume text extraction failed: {exc}"
    with connect() as db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS resumes (
                   id TEXT PRIMARY KEY, original_name TEXT NOT NULL, category TEXT NOT NULL,
                   stored_name TEXT NOT NULL, text_content TEXT NOT NULL,
                   uploaded_at TEXT NOT NULL
               )"""
        )
        db.execute(
            "INSERT INTO resumes (id, original_name, category, stored_name, text_content, uploaded_at) VALUES (?, ?, ?, ?, ?, ?)",
            (resume_id, file.filename, category, stored_name, text[:100000], datetime.now(timezone.utc).isoformat()),
        )
        log_event(db, "upload", "resume", resume_id, f"Uploaded resume: {file.filename}")
    return {"id": resume_id, "name": file.filename, "category": category, "text_extracted": bool(text)}


@app.get("/api/resumes")
def list_resumes():
    with connect() as db:
        rows = db.execute(
            "SELECT id, original_name, category, uploaded_at FROM resumes ORDER BY uploaded_at DESC"
        ).fetchall()
    return {"resumes": [dict(row) for row in rows]}


@app.get("/api/export/xlsx")
def export_xlsx():
    data = create_workbook()
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=CareerPilot_Opportunity_Tracker.xlsx"},
    )


@app.get("/api/export/csv")
def export_csv(
    search: str | None = None,
    status: str | None = None,
    eligibility: str | None = None,
):
    data = create_csv({"search": search, "status": status, "eligibility": eligibility})
    return Response(
        content=data,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=CareerPilot_Opportunities.csv"},
    )


@app.post("/api/import/xlsx")
async def import_xlsx(file: UploadFile = File(...)):
    if not file.filename or not file.filename.casefold().endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="Only XLSX imports are supported.")
    content = await file.read()
    if len(content) > 20 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Workbook exceeds the 20 MB limit.")
    from io import BytesIO
    from openpyxl import load_workbook
    try:
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid workbook: {exc}") from exc
    if "ALL OPPORTUNITIES" not in workbook.sheetnames:
        raise HTTPException(status_code=400, detail='Workbook must contain an "ALL OPPORTUNITIES" worksheet.')
    sheet = workbook["ALL OPPORTUNITIES"]
    headers = [str(cell.value).strip() if cell.value else "" for cell in sheet[1]]
    required = {"Company", "Job Title", "Official Link"}
    if not required.issubset(set(headers)):
        raise HTTPException(status_code=400, detail="Required columns: Company, Job Title, Official Link.")
    imported = 0
    duplicates = 0
    with connect() as db:
        profile = json.loads(db.execute("SELECT data_json FROM profile WHERE id=1").fetchone()["data_json"])
        for values in sheet.iter_rows(min_row=2, values_only=True):
            row = dict(zip(headers, values))
            title = str(row.get("Job Title") or "").strip()
            company = str(row.get("Company") or "").strip()
            official_url = str(row.get("Official Link") or "").strip()
            if not title or not company or not official_url or official_url == "Not specified":
                continue
            fingerprint = sha256(official_url.rstrip("/").lower().encode("utf-8")).hexdigest()
            if db.execute("SELECT 1 FROM opportunities WHERE fingerprint=?", (fingerprint,)).fetchone():
                duplicates += 1
                continue
            details = {
                "title": title, "company": company, "official_url": official_url,
                "source_url": str(row.get("Source Link") or official_url),
                "source_name": "Imported workbook", "category": str(row.get("Category") or UNKNOWN),
                "classification": str(row.get("Internship/Job") or UNKNOWN),
                "employment_type": UNKNOWN, "description": UNKNOWN,
                "required_degree": UNKNOWN, "eligible_branches": [],
                "eligible_graduation_years": [], "minimum_academic_score": None,
                "required_skills": [
                    value.strip() for value in str(row.get("Required Skills") or "").split(",") if value.strip()
                ],
                "preferred_skills": [], "experience_requirements": UNKNOWN,
                "location": str(row.get("Location") or UNKNOWN),
                "work_mode": str(row.get("Work Mode") or UNKNOWN),
                "duration": str(row.get("Duration") or UNKNOWN),
                "stipend": str(row.get("Stipend") or UNKNOWN),
                "salary": str(row.get("Salary") or UNKNOWN),
                "opening_date": UNKNOWN, "deadline": str(row.get("Deadline") or UNKNOWN),
                "recruiter_contact": UNKNOWN,
                "status": "needs_verification",
                "source_reliability": str(row.get("Source Reliability") or "C"),
                "nationality_restriction": UNKNOWN,
                "ai_notes": str(row.get("AI Notes") or "Imported from workbook; verify the source."),
            }
            label, reason, score, notes, missing = evaluate(details, profile)
            details["missing_skills"] = missing
            opportunity_id = str(uuid4())
            db.execute(
                """INSERT INTO opportunities
                   (id, fingerprint, title, company, status, date_found, last_verified,
                    source_reliability, details_json, eligibility, eligibility_reason, match_score, match_notes)
                   VALUES (?, ?, ?, ?, 'needs_verification', ?, NULL, ?, ?, ?, ?, ?, ?)""",
                (
                    opportunity_id, fingerprint, title, company, datetime.now(timezone.utc).date().isoformat(),
                    details["source_reliability"], json.dumps(details), label, reason, score, notes,
                ),
            )
            db.execute(
                "INSERT INTO applications (id, opportunity_id, updated_at) VALUES (?, ?, ?)",
                (str(uuid4()), opportunity_id, datetime.now(timezone.utc).isoformat()),
            )
            log_event(db, "import", "opportunity", opportunity_id, f"Imported {company} - {title}")
            imported += 1
    return {"imported": imported, "duplicates_skipped": duplicates}
