import csv
import io
import json
from datetime import date
from typing import Any

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo

from .database import connect


OPPORTUNITY_COLUMNS = [
    "Opportunity ID", "Date Found", "Company", "Job Title", "Category", "Internship/Job",
    "Eligibility", "Graduation Year", "Branch", "Location", "Work Mode", "Duration",
    "Stipend", "Salary", "Required Skills", "Missing Skills", "Match Score", "Priority",
    "Deadline", "Days Remaining", "Official Link", "Source Link", "Source Reliability",
    "Resume to Use", "Application Status", "Last Verified", "AI Notes",
]


def records(filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    filters = filters or {}
    with connect() as db:
        rows = db.execute(
            """SELECT o.*, a.status AS application_status
               FROM opportunities o LEFT JOIN applications a ON a.opportunity_id=o.id
               ORDER BY o.date_found DESC"""
        ).fetchall()
    output = []
    for row in rows:
        item = json.loads(row["details_json"])
        item.update({
            "id": row["id"], "date_found": row["date_found"], "company": row["company"],
            "title": row["title"], "eligibility": row["eligibility"],
            "eligibility_reason": row["eligibility_reason"], "match_score": row["match_score"],
            "match_notes": row["match_notes"], "last_verified": row["last_verified"] or "Not specified",
            "source_reliability": row["source_reliability"],
            "application_status": row["application_status"] or "Discovered",
        })
        if filters.get("status") and item.get("status") != filters["status"]:
            continue
        if filters.get("eligibility") and item.get("eligibility") != filters["eligibility"]:
            continue
        if filters.get("search"):
            query = filters["search"].casefold()
            if query not in (item["title"] + " " + item["company"] + " " + item.get("description", "")).casefold():
                continue
        output.append(item)
    return output


def _row(item: dict[str, Any]) -> list[Any]:
    deadline = item.get("deadline", "Not specified")
    try:
        remaining: Any = (date.fromisoformat(deadline) - date.today()).days
    except (ValueError, TypeError):
        remaining = "Not specified"
    priority = "High" if item["match_score"] >= 75 and item["eligibility"] in {"GREEN", "YELLOW"} else "Normal"
    missing = item.get("missing_skills", [])
    return [
        item["id"], item["date_found"], item["company"], item["title"],
        item.get("category", "Not specified"), item.get("classification", "Not specified"),
        item["eligibility"], ", ".join(map(str, item.get("eligible_graduation_years", []))) or "Not specified",
        ", ".join(item.get("eligible_branches", [])) or "Not specified",
        item.get("location", "Not specified"), item.get("work_mode", "Not specified"),
        item.get("duration", "Not specified"), item.get("stipend", "Not specified"),
        item.get("salary", "Not specified"), ", ".join(item.get("required_skills", [])) or "Not specified",
        ", ".join(missing) or "Not specified", item["match_score"], priority,
        deadline, remaining, item.get("official_url", "Not specified"),
        item.get("source_url", "Not specified"), item["source_reliability"],
        item.get("recommended_resume", "Not specified"), item["application_status"],
        item["last_verified"], item.get("ai_notes", item["match_notes"]),
    ]


def create_workbook() -> bytes:
    all_items = records()
    open_items = [
        item for item in all_items
        if item.get("status") == "open" and item["eligibility"] in {"GREEN", "YELLOW"}
        and item["match_score"] >= 75
    ]
    applied_items = []
    with connect() as db:
        applied = db.execute(
            """SELECT o.company, o.title, a.date_applied, a.resume_used, a.cover_letter,
                      a.application_id, a.confirmation_received, a.follow_up_date,
                      a.status AS application_status, a.interview_date, a.outcome
               FROM applications a JOIN opportunities o
               ON o.id=a.opportunity_id WHERE a.status='Applied'"""
        ).fetchall()
        companies = db.execute("SELECT company, details_json FROM opportunities GROUP BY company").fetchall()
        reports = db.execute("SELECT report_date, data_json FROM daily_reports ORDER BY report_date DESC").fetchall()
    for row in applied:
        applied_items.append([
            row["company"], row["title"], row["date_applied"] or "Not specified",
            row["resume_used"], row["cover_letter"], row["application_id"],
            "Yes" if row["confirmation_received"] else "No", row["follow_up_date"] or "Not specified",
            row["application_status"], row["interview_date"] or "Not specified", row["outcome"],
        ])

    workbook = Workbook()
    all_sheet = workbook.active
    all_sheet.title = "ALL OPPORTUNITIES"
    _write_table(all_sheet, OPPORTUNITY_COLUMNS, [_row(item) for item in all_items], "AllOpportunities")

    high = workbook.create_sheet("HIGH PRIORITY")
    _write_table(high, OPPORTUNITY_COLUMNS, [_row(item) for item in open_items], "HighPriority")

    applied_sheet = workbook.create_sheet("APPLIED")
    _write_table(
        applied_sheet,
        ["Company", "Position", "Date Applied", "Resume Used", "Cover Letter", "Application ID",
         "Confirmation Received", "Follow-up Date", "Current Status", "Interview Date", "Outcome"],
        applied_items, "AppliedApplications",
    )

    deadline_sheet = workbook.create_sheet("DEADLINES")
    due_rows = []
    for item in all_items:
        row = _row(item)
        if isinstance(row[19], int) and row[19] <= 7:
            due_rows.append([row[0], row[2], row[3], row[18], row[19], row[6], item.get("status")])
    _write_table(deadline_sheet, ["Opportunity ID", "Company", "Position", "Deadline", "Days Remaining", "Eligibility", "Status"], due_rows, "UpcomingDeadlines")

    company_rows = []
    for row in companies:
        company_rows.append([row["company"], "Not specified", "Not specified", "Not specified", "Not specified", "Not specified", "No", ""])
    _write_table(
        workbook.create_sheet("COMPANY DATABASE"),
        ["Company", "Industry", "Official Website", "Careers Page", "Location", "Recruiter Contact", "Previously Applied", "Notes"],
        company_rows, "CompanyDatabase",
    )

    gap_rows = []
    with connect() as db:
        profile = json.loads(db.execute("SELECT data_json FROM profile WHERE id=1").fetchone()["data_json"])
    profile_skills = {s.casefold() for s in profile.get("skills", [])}
    for item in all_items:
        for skill in item.get("required_skills", []):
            found = any(skill.casefold() in existing or existing in skill.casefold() for existing in profile_skills)
            gap_rows.append([item["title"], skill, "Yes" if found else "No", "No" if found else "Yes", "Required", "Not specified"])
    _write_table(
        workbook.create_sheet("SKILL GAP ANALYSIS"),
        ["Opportunity", "Required Skill", "Existing Skill", "Skill Gap", "Importance", "Suggested Learning Resource"],
        gap_rows, "SkillGapAnalysis",
    )

    daily_rows = []
    for row in reports:
        report = json.loads(row["data_json"])
        counts = report["counts"]
        daily_rows.append([
            row["report_date"], counts["total_discovered"], counts["new_opportunities"],
            counts["eligible_opportunities"], counts["high_priority"], counts["paid_internships"],
            counts["remote_opportunities"], counts["applications_prepared"],
            counts["applications_submitted"], counts["deadlines_approaching"],
        ])
    _write_table(
        workbook.create_sheet("DAILY REPORTS"),
        ["Date", "Total Discovered", "New Opportunities", "Eligible Opportunities", "High Priority",
         "Paid Internships", "Remote Opportunities", "Applications Prepared",
         "Applications Submitted", "Deadlines Approaching"],
        daily_rows, "DailyReports",
    )

    stream = io.BytesIO()
    workbook.save(stream)
    return stream.getvalue()


def _write_table(sheet, headers: list[str], rows: list[list[Any]], table_name: str) -> None:
    sheet.append(headers)
    for row in rows:
        sheet.append(row)
    header_fill = PatternFill("solid", fgColor="173B57")
    for cell in sheet[1]:
        cell.fill = header_fill
        cell.font = Font(color="FFFFFF", bold=True)
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    if rows:
        table = Table(displayName=table_name, ref=sheet.dimensions)
        table.tableStyleInfo = TableStyleInfo(
            name="TableStyleMedium2", showFirstColumn=False, showLastColumn=False,
            showRowStripes=True, showColumnStripes=False,
        )
        sheet.add_table(table)
    sheet.row_dimensions[1].height = 30
    for column in sheet.columns:
        letter = column[0].column_letter
        width = min(42, max(14, max(len(str(cell.value or "")) for cell in column) + 2))
        sheet.column_dimensions[letter].width = width
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if isinstance(cell.value, str) and cell.value.startswith(("https://", "http://")):
                cell.hyperlink = cell.value
                cell.style = "Hyperlink"
    if sheet.title in {"ALL OPPORTUNITIES", "HIGH PRIORITY"} and rows:
        sheet.conditional_formatting.add(
            f"G2:G{sheet.max_row}",
            FormulaRule(formula=['G2="GREEN"'], fill=PatternFill("solid", fgColor="C6EFCE")),
        )
        sheet.conditional_formatting.add(
            f"G2:G{sheet.max_row}",
            FormulaRule(formula=['G2="RED"'], fill=PatternFill("solid", fgColor="FFC7CE")),
        )
        sheet.conditional_formatting.add(
            f"T2:T{sheet.max_row}",
            CellIsRule(operator="lessThanOrEqual", formula=["1"], fill=PatternFill("solid", fgColor="FFC7CE")),
        )
    if sheet.title == "DEADLINES" and rows:
        sheet.conditional_formatting.add(
            f"E2:E{sheet.max_row}",
            CellIsRule(operator="lessThanOrEqual", formula=["1"], fill=PatternFill("solid", fgColor="FFC7CE")),
        )


def create_csv(filters: dict[str, Any] | None = None) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(OPPORTUNITY_COLUMNS)
    writer.writerows(_row(item) for item in records(filters))
    return output.getvalue()
