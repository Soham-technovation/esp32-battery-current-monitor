"""Run configured discovery sources, the daily report and opt-in notifications."""

import json
import urllib.parse
import urllib.request


BASE = "http://127.0.0.1:8000"


def post(path: str) -> dict:
    request = urllib.request.Request(BASE + path, data=b"", method="POST")
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.load(response)


def get(path: str) -> dict:
    with urllib.request.urlopen(BASE + path, timeout=120) as response:
        return json.load(response)


def main() -> None:
    discovery = post("/api/discovery/run-all")
    report = get("/api/reports/daily")
    notifications = post("/api/notifications/dispatch")
    print(json.dumps({
        "discovery": discovery,
        "report": report["date"],
        "notifications": notifications["delivered"],
    }, indent=2))


if __name__ == "__main__":
    main()
