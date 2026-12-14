import hashlib
import ipaddress
import json
import re
import socket
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.parse import urlparse
from uuid import uuid4

from .database import connect, log_event
from .matching import UNKNOWN, evaluate


MAX_FEED_BYTES = 2_000_000
TIMEOUT_SECONDS = 12


def _public_https_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Feed URL must be an HTTPS URL without embedded credentials.")
    try:
        addresses = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError("Feed host could not be resolved.") from exc
    for address in addresses:
        host_address = address[4][0]
        try:
            ip = ipaddress.ip_address(host_address)
        except ValueError as exc:
            raise ValueError("Feed host resolved to an invalid network address.") from exc
        if not ip.is_global:
            raise ValueError("Feed host resolves to a non-public network address.")
    return url


def _text(element: ET.Element, *names: str) -> str:
    for name in names:
        found = element.find(name)
        if found is not None and found.text:
            return re.sub(r"\s+", " ", found.text).strip()
    return ""


def parse_feed(xml_data: bytes, source_name: str, source_url: str) -> list[dict]:
    root = ET.fromstring(xml_data)
    items = root.findall(".//item")
    if not items:
        items = [element for element in root.findall(".//{*}entry")]
    results = []
    for item in items:
        title = _text(item, "title", "{*}title")
        link_element = item.find("link")
        if link_element is None:
            link_element = item.find("{*}link")
        link = ""
        if link_element is not None:
            link = link_element.attrib.get("href", "") or (link_element.text or "")
        if not title or not link:
            continue
        if urlparse(link).scheme not in {"http", "https"}:
            continue
        description = _text(item, "description", "{*}summary", "{*}content", "content:encoded")
        results.append({
            "title": title,
            "company": UNKNOWN,
            "source_name": source_name,
            "source_url": source_url,
            "official_url": link,
            "description": re.sub(r"<[^>]+>", " ", description)[:8000] if description else UNKNOWN,
            "status": "needs_verification",
            "source_reliability": "C",
        })
    return results


def ingest_feed(source_name: str, url: str) -> dict:
    _public_https_url(url)
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "CareerPilotAI/1.0 (+user-configured RSS/Atom ingestion)"},
    )
    run_id = str(uuid4())
    started = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        db.execute(
            "INSERT INTO discovery_runs (id, source_name, started_at) VALUES (?, ?, ?)",
            (run_id, source_name, started),
        )
        profile = json.loads(db.execute("SELECT data_json FROM profile WHERE id=1").fetchone()["data_json"])
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            if response.status != 200:
                raise ValueError(f"Feed returned HTTP {response.status}.")
            data = response.read(MAX_FEED_BYTES + 1)
            if len(data) > MAX_FEED_BYTES:
                raise ValueError("Feed exceeds the 2 MB size limit.")
        candidates = parse_feed(data, source_name, url)
        created = 0
        with connect() as db:
            for candidate in candidates:
                details = {
                    "title": candidate["title"], "company": candidate["company"],
                    "source_name": source_name, "source_url": url,
                    "official_url": candidate["official_url"],
                    "description": candidate["description"], "category": UNKNOWN,
                    "classification": UNKNOWN, "employment_type": UNKNOWN,
                    "required_degree": UNKNOWN, "eligible_branches": [],
                    "eligible_graduation_years": [], "minimum_academic_score": None,
                    "required_skills": [], "preferred_skills": [],
                    "experience_requirements": UNKNOWN, "location": UNKNOWN,
                    "work_mode": UNKNOWN, "duration": UNKNOWN, "stipend": UNKNOWN,
                    "salary": UNKNOWN, "opening_date": UNKNOWN, "deadline": UNKNOWN,
                    "recruiter_contact": UNKNOWN, "status": "needs_verification",
                    "source_reliability": "C",
                }
                fingerprint = hashlib.sha256(
                    (candidate["official_url"].rstrip("/").lower()).encode("utf-8")
                ).hexdigest()
                if db.execute("SELECT 1 FROM opportunities WHERE fingerprint=?", (fingerprint,)).fetchone():
                    continue
                label, reason, score, notes, _ = evaluate(details, profile)
                opportunity_id = str(uuid4())
                db.execute(
                    """INSERT INTO opportunities
                    (id, fingerprint, title, company, status, date_found, source_reliability,
                     details_json, eligibility, eligibility_reason, match_score, match_notes)
                    VALUES (?, ?, ?, ?, ?, ?, 'C', ?, ?, ?, ?, ?)""",
                    (opportunity_id, fingerprint, details["title"], UNKNOWN, "needs_verification",
                     datetime.now(timezone.utc).date().isoformat(), json.dumps(details),
                     label, reason, score, notes),
                )
                db.execute(
                    """INSERT INTO applications (id, opportunity_id, updated_at)
                    VALUES (?, ?, ?)""",
                    (str(uuid4()), opportunity_id, datetime.now(timezone.utc).isoformat()),
                )
                log_event(db, "ingest", "opportunity", opportunity_id, f"Imported from feed: {source_name}")
                created += 1
            db.execute(
                "UPDATE discovery_runs SET completed_at=?, discovered_count=?, new_count=? WHERE id=?",
                (datetime.now(timezone.utc).isoformat(), len(candidates), created, run_id),
            )
        return {"run_id": run_id, "discovered": len(candidates), "new": created, "duplicates_skipped": len(candidates) - created}
    except (urllib.error.URLError, TimeoutError, ET.ParseError, ValueError) as exc:
        with connect() as db:
            db.execute(
                "UPDATE discovery_runs SET completed_at=?, error=? WHERE id=?",
                (datetime.now(timezone.utc).isoformat(), str(exc), run_id),
            )
        raise ValueError(f"Feed ingestion failed: {exc}") from exc
