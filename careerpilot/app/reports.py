import json
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

from .database import connect, log_event


def build_daily_report() -> dict:
    today = date.today()
    with connect() as db:
        rows = db.execute(
            "SELECT * FROM opportunities ORDER BY match_score DESC, date_found DESC"
        ).fetchall()
        opportunities = []
        for row in rows:
            details = json.loads(row["details_json"])
            opportunities.append((row, details))

        fresh = [
            (row, details) for row, details in opportunities
            if row["date_found"] == today.isoformat()
            and details.get("status") not in {"closed", "expired"}
        ]
        open_rows = [(row, details) for row, details in opportunities if details.get("status") == "open"]
        eligible = [(row, details) for row, details in open_rows if row["eligibility"] in {"GREEN", "YELLOW"}]
        high_priority = [(row, details) for row, details in eligible if row["match_score"] >= 75]
        deadline_soon = []
        for row, details in open_rows:
            try:
                due = date.fromisoformat(details.get("deadline", ""))
            except ValueError:
                continue
            if 0 <= (due - today).days <= 7:
                deadline_soon.append(details["title"])
        report = {
            "date": today.isoformat(),
            "counts": {
                "total_discovered": len(opportunities),
                "new_opportunities": len(fresh),
                "eligible_opportunities": len(eligible),
                "high_priority": len(high_priority),
                "paid_internships": sum(
                    1 for _, item in open_rows
                    if item.get("classification") == "Internship"
                    and item.get("stipend") not in {"Not specified", "Unpaid", ""}
                ),
                "remote_opportunities": sum(
                    1 for _, item in open_rows if "remote" in item.get("work_mode", "").lower()
                ),
                "applications_prepared": 0,
                "applications_submitted": db.execute(
                    "SELECT COUNT(*) FROM applications WHERE status='Applied'"
                ).fetchone()[0],
                "deadlines_approaching": len(deadline_soon),
            },
            "top_opportunities": [
                {
                    "company": details["company"],
                    "position": details["title"],
                    "location": details["location"],
                    "stipend": details["stipend"],
                    "duration": details["duration"],
                    "eligibility": row["eligibility"],
                    "match_score": row["match_score"],
                    "deadline": details["deadline"],
                    "resume": "Not specified",
                    "application_link": details["official_url"],
                    "why_it_matches": row["match_notes"],
                    "eligibility_reason": row["eligibility_reason"],
                    "missing_skills": [],
                    "next_action": "Review the official listing and verify eligibility.",
                }
                for row, details in high_priority[:5]
            ],
            "important_actions": [
                "Review newly discovered listings and verify their official application pages.",
                "Update your academic score if an opportunity states a minimum.",
                "Add relevant resumes to the resume library when resume matching is enabled.",
                "Check approaching deadlines on the Deadlines worksheet.",
                "Record application status only after you submit it yourself.",
            ],
            "notice": (
                "Counts include only records in this database. Feed imports are unverified and "
                "are not counted as open or eligible until reviewed."
            ),
        }
        db.execute(
            "INSERT OR REPLACE INTO daily_reports (id, report_date, data_json, created_at) VALUES (?, ?, ?, ?)",
            (str(uuid4()), today.isoformat(), json.dumps(report), datetime.now(timezone.utc).isoformat()),
        )
        log_event(db, "generate", "daily_report", today.isoformat(), "Generated daily opportunity summary.")
        return report


def upcoming_deadlines(days: int = 7) -> list[dict]:
    today = date.today()
    end = today + timedelta(days=days)
    with connect() as db:
        rows = db.execute("SELECT * FROM opportunities").fetchall()
    result = []
    for row in rows:
        details = json.loads(row["details_json"])
        try:
            deadline = date.fromisoformat(details.get("deadline", ""))
        except ValueError:
            continue
        if deadline <= end:
            result.append({
                "id": row["id"], "company": row["company"], "title": row["title"],
                "deadline": deadline.isoformat(), "days_remaining": (deadline - today).days,
                "status": details.get("status", "needs_verification"),
            })
    return sorted(result, key=lambda item: item["deadline"])
