"""Generate an empty CareerPilot workbook with the required worksheet structure."""

from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill


SHEETS = {
    "ALL OPPORTUNITIES": [
        "Opportunity ID", "Date Found", "Company", "Job Title", "Category", "Internship/Job",
        "Eligibility", "Graduation Year", "Branch", "Location", "Work Mode", "Duration",
        "Stipend", "Salary", "Required Skills", "Missing Skills", "Match Score", "Priority",
        "Deadline", "Days Remaining", "Official Link", "Source Link", "Source Reliability",
        "Resume to Use", "Application Status", "Last Verified", "AI Notes",
    ],
    "HIGH PRIORITY": [
        "Opportunity ID", "Date Found", "Company", "Job Title", "Category", "Internship/Job",
        "Eligibility", "Graduation Year", "Branch", "Location", "Work Mode", "Duration",
        "Stipend", "Salary", "Required Skills", "Missing Skills", "Match Score", "Priority",
        "Deadline", "Days Remaining", "Official Link", "Source Link", "Source Reliability",
        "Resume to Use", "Application Status", "Last Verified", "AI Notes",
    ],
    "APPLIED": [
        "Company", "Position", "Date Applied", "Resume Used", "Cover Letter", "Application ID",
        "Confirmation Received", "Follow-up Date", "Current Status", "Interview Date", "Outcome",
    ],
    "DEADLINES": [
        "Opportunity ID", "Company", "Position", "Deadline", "Days Remaining", "Eligibility", "Status",
    ],
    "COMPANY DATABASE": [
        "Company", "Industry", "Official Website", "Careers Page", "Location",
        "Recruiter Contact", "Previously Applied", "Notes",
    ],
    "SKILL GAP ANALYSIS": [
        "Opportunity", "Required Skill", "Existing Skill", "Skill Gap",
        "Importance", "Suggested Learning Resource",
    ],
    "DAILY REPORTS": [
        "Date", "Total Discovered", "New Opportunities", "Eligible Opportunities", "High Priority",
        "Paid Internships", "Remote Opportunities", "Applications Prepared",
        "Applications Submitted", "Deadlines Approaching",
    ],
}


def main() -> None:
    output = Path(__file__).resolve().parents[1] / "CareerPilot_Opportunity_Tracker.xlsx"
    workbook = Workbook()
    workbook.remove(workbook.active)
    for name, headers in SHEETS.items():
        sheet = workbook.create_sheet(name)
        sheet.append(headers)
        sheet.freeze_panes = "A2"
        for cell in sheet[1]:
            cell.font = Font(color="FFFFFF", bold=True)
            cell.fill = PatternFill("solid", fgColor="173B57")
        for column in sheet.columns:
            sheet.column_dimensions[column[0].column_letter].width = 16
    workbook.save(output)
    print(output)


if __name__ == "__main__":
    main()
