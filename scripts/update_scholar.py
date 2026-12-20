#!/usr/bin/env python3
"""Sync Google Scholar metrics, publications, and explicitly identified patents."""
from __future__ import annotations

import html
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from scholarly import scholarly

PROFILE_ID = os.getenv("GOOGLE_SCHOLAR_USER_ID", "VHZ3VFsAAAAJ")
OUTPUT = Path("data/scholar.json")
PROFILE_URL = f"https://scholar.google.com/citations?user={PROFILE_ID}&hl=en"


def as_year(value: object) -> int | None:
    match = re.search(r"\b(19|20)\d{2}\b", str(value or ""))
    return int(match.group(0)) if match else None


def normalize_title(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.casefold())


def google_patents_id(url: str) -> str | None:
    match = re.search(r"/patent/([A-Z]{2}[A-Z0-9.,-]+)", url)
    return match.group(1) if match else None


def is_patent(pub: dict, bib: dict, url: str) -> bool:
    venue = " ".join(str(bib.get(k, "")) for k in ("venue", "citation", "pub_type"))
    host = urlparse(url).netloc.casefold()
    return "patents.google." in host or bool(re.search(r"\bpatent\b", venue, re.I))


def fetch_scholar_data() -> tuple[dict[str, int], list[dict], list[dict]]:
    author = scholarly.search_author_id(PROFILE_ID)
    author = scholarly.fill(author, sections=["indices", "publications"])

    metrics = {
        "h_index": author.get("hindex"),
        "i10_index": author.get("i10index"),
        "citations": author.get("citedby"),
    }
    if not isinstance(metrics["h_index"], int) or metrics["h_index"] < 0:
        raise RuntimeError(f"Invalid Google Scholar h-index: {metrics['h_index']!r}")
    for key in ("i10_index", "citations"):
        if metrics[key] is not None:
            metrics[key] = int(metrics[key])

    papers: list[dict] = []
    patents: list[dict] = []
    seen_papers: set[str] = set()
    seen_patents: set[str] = set()

    for item in author.get("publications", []):
        bib = item.get("bib") or {}
        title = str(bib.get("title") or "").strip()
        if not title:
            continue

        raw_url = str(item.get("pub_url") or item.get("eprint_url") or "").strip()
        url = raw_url if urlparse(raw_url).scheme == "https" else ""
        year = as_year(bib.get("pub_year") or bib.get("year"))
        authors = html.escape(str(bib.get("author") or "Google Scholar profile"))
        venue = html.escape(str(bib.get("venue") or bib.get("journal") or bib.get("publisher") or "").strip())
        safe_title = html.escape(title)
        key = normalize_title(title)

        if is_patent(item, bib, url):
            if key in seen_patents:
                continue
            seen_patents.add(key)
            patent_id = google_patents_id(url) if url else None
            patents.append({
                "year": year or 0,
                "id": patent_id or "",
                "url": url,
                "title": safe_title,
                "hvp": False,
                "source": "Google Scholar",
            })
            continue

        if key in seen_papers:
            continue
        seen_papers.add(key)
        venue_lower = venue.casefold()
        pub_type = "thesis" if any(x in venue_lower for x in ("thesis", "dissertation")) else (
            "conference" if any(x in venue_lower for x in ("conference", "proceedings", "symposium", "workshop")) else "journal"
        )
        citation_id = str(item.get("author_pub_id") or item.get("citation_id") or "")
        scholar_item_url = (
            f"https://scholar.google.com/citations?view_op=view_citation&hl=en&user={PROFILE_ID}&citation_for_view={citation_id}"
            if citation_id else PROFILE_URL
        )
        papers.append({
            "type": pub_type,
            "selected": False,
            "year": year or 0,
            "badge": venue or "Google Scholar",
            "style": "green" if pub_type == "journal" else "blue" if pub_type == "conference" else "slate",
            "title": safe_title,
            "authors": authors,
            "venue": f"{venue}, {year}." if venue and year else venue or (str(year) if year else "Google Scholar record"),
            "titleUrl": url or scholar_item_url,
            "links": [{"label": "Google Scholar", "url": scholar_item_url, "kind": "ext"}],
            "source": "Google Scholar",
        })

    return metrics, papers, patents


def main() -> int:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    last_error = None
    for attempt, delay in enumerate((0, 20, 60), start=1):
        if delay:
            print(f"Retrying Google Scholar request in {delay}s (attempt {attempt}/3)...")
            time.sleep(delay)
        try:
            metrics, papers, patents = fetch_scholar_data()
            break
        except Exception as exc:
            last_error = exc
            print(f"Attempt {attempt}/3 failed: {exc}", file=sys.stderr)
    else:
        print(f"Unable to retrieve Google Scholar data: {last_error}", file=sys.stderr)
        return 1

    current = json.loads(OUTPUT.read_text(encoding="utf-8")) if OUTPUT.exists() else {}
    comparison = {**metrics, "publications": papers, "patents": patents}
    if all(current.get(key) == value for key, value in comparison.items()) and current.get("last_updated"):
        print("Google Scholar data is unchanged; no commit is needed.")
        return 0

    payload = {
        **metrics,
        "profile_id": PROFILE_ID,
        "profile_url": PROFILE_URL,
        "last_updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "publications": papers,
        "patents": patents,
    }

    OUTPUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Updated Scholar data: {len(papers)} papers, {len(patents)} patents.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
