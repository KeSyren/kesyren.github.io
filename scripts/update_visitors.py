#!/usr/bin/env python3
"""Synchronize visitor totals from a JSON statistics endpoint.

Expected response:
{
  "visits": 1416,
  "regions": 56
}

The endpoint URL is supplied through MAPMYVISITORS_STATS_URL.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

OUTPUT = Path("data/visitors.yml")


def main() -> None:
    url = os.environ.get("MAPMYVISITORS_STATS_URL", "").strip()
    if not url:
        raise RuntimeError(
            "MAPMYVISITORS_STATS_URL is not configured. Add the verified "
            "MapMyVisitors JSON endpoint as a GitHub Actions repository secret."
        )

    request = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "visitor-stats-sync/1.0"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))

    if not isinstance(payload, dict):
        raise ValueError("Statistics endpoint must return a JSON object.")

    visits = payload.get("visits")
    regions = payload.get("regions")
    for name, value in (("visits", visits), ("regions", regions)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"'{name}' must be a non-negative integer; got {value!r}.")

    updated = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    content = (
        "# Visitor statistics synchronized from MapMyVisitors.\n"
        f"visits: {visits}\n"
        f"regions: {regions}\n"
        f'last_updated: "{updated}"\n'
        'source: "MapMyVisitors"\n'
    )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    old_content = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
    if old_content == content:
        print("Visitor statistics are unchanged.")
        return

    OUTPUT.write_text(content, encoding="utf-8")
    print(f"Updated visitor statistics: visits={visits}, regions={regions}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise
