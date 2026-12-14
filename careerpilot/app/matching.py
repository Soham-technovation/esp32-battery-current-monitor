import re
from datetime import date
from typing import Any


UNKNOWN = "Not specified"
ELIGIBILITY = {"GREEN", "YELLOW", "RED", "UNKNOWN"}


def _norm(value: str) -> str:
    return re.sub(r"\s+", " ", value.casefold()).strip()


def evaluate(details: dict[str, Any], profile: dict[str, Any]) -> tuple[str, str, int, str, list[str]]:
    reasons: list[str] = []
    hard_failures: list[str] = []
    needs_confirmation: list[str] = []

    eligible_years = details.get("eligible_graduation_years") or []
    if eligible_years and profile.get("graduation_year") not in eligible_years:
        hard_failures.append(
            f"Graduation year {profile.get('graduation_year')} is not in the stated eligible years "
            f"({', '.join(map(str, eligible_years))})."
        )
    elif eligible_years:
        reasons.append(f"Graduation year {profile.get('graduation_year')} is explicitly eligible.")

    degree_requirement = details.get("required_degree", UNKNOWN)
    branch_requirement = details.get("eligible_branches") or []
    if degree_requirement != UNKNOWN and _norm(degree_requirement) not in _norm(profile.get("degree", "")):
        if _norm(profile.get("degree", "")) not in _norm(degree_requirement):
            hard_failures.append(f"Required degree is {degree_requirement}; profile degree is {profile.get('degree')}.")
    if branch_requirement:
        branch = _norm(profile.get("branch", ""))
        branch_aliases = {
            "ece": ("ece", "electronics", "communication"),
            "electronics": ("electronics",),
            "electronics and communication": ("ece", "electronics", "communication"),
        }
        branch_matches = False
        for item in branch_requirement:
            normalized_item = _norm(item)
            aliases = branch_aliases.get(normalized_item, (normalized_item,))
            branch_matches = (
                normalized_item in branch
                or branch in normalized_item
                or any(alias in branch for alias in aliases)
            )
            if branch_matches:
                break
        if not branch_matches:
            hard_failures.append(f"Eligible branches do not include {profile.get('branch')}.")
        else:
            reasons.append(f"{profile.get('branch')} is among the stated eligible branches.")

    minimum_score = details.get("minimum_academic_score")
    profile_score = profile.get("academic_score")
    if minimum_score is not None:
        if profile_score is None:
            needs_confirmation.append("The listing sets a minimum academic score, but no score is in the profile.")
        elif float(profile_score) < float(minimum_score):
            hard_failures.append(
                f"Profile {profile.get('academic_score_type', 'academic score')} "
                f"({profile_score}) is below the stated minimum ({minimum_score})."
            )

    required_skills = details.get("required_skills") or []
    known_skills = {_norm(skill) for skill in profile.get("skills", [])}
    missing_skills = [
        skill for skill in required_skills
        if _norm(skill) not in known_skills
        and not any(_norm(skill) in known or known in _norm(skill) for known in known_skills)
    ]
    if missing_skills:
        needs_confirmation.append("Required skills not found in the profile: " + ", ".join(missing_skills) + ".")
    elif required_skills:
        reasons.append("All listed required skills match the profile.")

    restriction = details.get("nationality_restriction", UNKNOWN)
    if restriction != UNKNOWN:
        restrictions = _norm(restriction)
        if "india" in restrictions or "indian" in restrictions:
            reasons.append("The stated nationality restriction is compatible with the India-based profile.")
        elif "citizen" in restrictions or "national" in restrictions or "work authorization" in restrictions:
            needs_confirmation.append("The stated nationality or work-authorization restriction needs confirmation.")
        else:
            needs_confirmation.append(f"Nationality restriction needs review: {restriction}.")

    if hard_failures:
        label = "RED"
        reasons.extend(hard_failures)
    elif needs_confirmation:
        label = "YELLOW"
        reasons.extend(needs_confirmation)
    elif details.get("status") not in {"open", "closed", "expired"}:
        label = "UNKNOWN"
        reasons.append("Listing status has not been verified as currently open.")
    elif details.get("status") != "open":
        label = "RED"
        reasons.append(f"Listing is marked {details.get('status')}; it is not currently open.")
    else:
        label = "GREEN"
        reasons.append("No stated mandatory eligibility conflict was found and the listing is marked open.")

    skill_score = round(30 * (len(required_skills) - len(missing_skills)) / len(required_skills)) if required_skills else 15
    degree_score = 20 if not hard_failures or not any("degree" in item.lower() or "branch" in item.lower() for item in hard_failures) else 0
    year_score = 15 if not eligible_years or profile.get("graduation_year") in eligible_years else 0
    profile_interests = [_norm(item) for item in profile.get("interests", [])]
    category = _norm(details.get("category", ""))
    title_and_desc = _norm(f"{details.get('title', '')} {details.get('description', '')}")
    interest_match = any(
        term in title_and_desc or term in category
        for term in profile_interests
    )
    interest_score = 15 if interest_match else 8
    compensation = str(details.get("stipend", UNKNOWN)).strip()
    compensation_score = 10 if compensation not in {"", UNKNOWN, "Unpaid"} else (0 if compensation == "Unpaid" else 5)
    location = _norm(details.get("location", ""))
    preferred = [_norm(item) for item in profile.get("preferred_locations", [])]
    location_score = 5 if not location or any(item in location or location in item for item in preferred) else 2
    deadline = details.get("deadline")
    if details.get("status") == "open" and deadline:
        try:
            deadline_score = 5 if date.fromisoformat(deadline) >= date.today() else 0
        except ValueError:
            deadline_score = 2
    else:
        deadline_score = 2
    score = min(100, max(0, skill_score + degree_score + year_score + interest_score + compensation_score + location_score + deadline_score))
    missing = missing_skills
    return label, " ".join(reasons), score, (
        f"Skills {skill_score}/30; degree/branch {degree_score}/20; graduation year "
        f"{year_score}/15; interests {interest_score}/15; compensation {compensation_score}/10; "
        f"location {location_score}/5; deadline/status {deadline_score}/5."
    ), missing
