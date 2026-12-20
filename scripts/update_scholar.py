#!/usr/bin/env python3
"""Fetch public Google Scholar profile metrics and update data/scholar.json."""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from scholarly import scholarly

PROFILE_ID = os.getenv("GOOGLE_SCHOLAR_USER_ID", "VHZ3VFsAAAAJ")
OUTPUT = Path("data/scholar.json")


def fetch_metrics() -> dict[str, int]:
    author = scholarly.search_author_id(PROFILE_ID)
    author = scholarly.fill(author, sections=[])
    metrics = {
        "h_index": author.get("hindex"),
        "i10_index": author.get("i10index"),
        "citations": author.get("citedby"),
    }
    if not isinstance(metrics["h_index"], int) or metrics["h_index"] < 0:
        raise RuntimeError(f"Google Scholar returned an invalid h-index: {metrics['h_index']!r}")
    for key in ("i10_index", "citations"):
        if metrics[key] is not None:
            metrics[key] = int(metrics[key])
    return metrics


def main() -> int:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    last_error = None
    for attempt, delay in enumerate((0, 20, 60), start=1):
        if delay:
            print(f"Retrying Google Scholar request in {delay}s (attempt {attempt}/3)...")
            time.sleep(delay)
        try:
            metrics = fetch_metrics()
            break
        except Exception as exc:  # network errors, rate limits, parser changes
            last_error = exc
            print(f"Attempt {attempt}/3 failed: {exc}", file=sys.stderr)
    else:
        print(f"Unable to retrieve Google Scholar metrics: {last_error}", file=sys.stderr)
        return 1

    current = {}
    if OUTPUT.exists():
        current = json.loads(OUTPUT.read_text(encoding="utf-8"))

    previous = {key: current.get(key) for key in metrics}
    if previous == metrics and current.get("last_updated"):
        print("Google Scholar metrics are unchanged; no file update is needed.")
        return 0

    payload = {
        **metrics,
        "profile_id": PROFILE_ID,
        "profile_url": f"https://scholar.google.com/citations?user={PROFILE_ID}&hl=en",
        "last_updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    OUTPUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("Updated Scholar metrics:", json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
