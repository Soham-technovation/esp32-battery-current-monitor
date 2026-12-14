"""Invoke the local CareerPilot daily report endpoint."""

import json
import urllib.request


URL = "http://127.0.0.1:8000/api/reports/daily"


def main() -> None:
    with urllib.request.urlopen(URL, timeout=30) as response:
        report = json.load(response)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
