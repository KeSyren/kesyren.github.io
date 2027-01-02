#!/usr/bin/env python3
"""Extract public aggregate analytics from a MapMyVisitors stats page.

The public page is the source; no undocumented JSON API or account credentials
are required. Raw visitor IP addresses are deliberately not persisted.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

PAGE_URL = os.environ.get(
    "MAPMYVISITORS_PAGE_URL",
    "https://mapmyvisitors.com/web/1c4x2",
).strip()
JSON_OUTPUT = Path("data/visitors.json")
YAML_OUTPUT = Path("data/visitors.yml")


def clean(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


class PageParser(HTMLParser):
    """Collect visible text and HTML table rows without external dependencies."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.text_parts: list[str] = []
        self.tables: list[list[list[str]]] = []
        self._table_depth = 0
        self._row: list[str] | None = None
        self._cell: list[str] | None = None
        self._current_table: list[list[str]] | None = None
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in {"script", "style", "noscript"}:
            self._skip_depth += 1
        if self._skip_depth:
            return
        if tag == "table":
            if self._table_depth == 0:
                self._current_table = []
            self._table_depth += 1
        elif tag == "tr" and self._table_depth and self._row is None:
            self._row = []
        elif tag in {"td", "th"} and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript"} and self._skip_depth:
            self._skip_depth -= 1
        if self._skip_depth:
            return
        if tag in {"td", "th"} and self._cell is not None:
            self._row.append(clean(" ".join(self._cell)))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if self._current_table is not None and any(self._row):
                self._current_table.append(self._row)
            self._row = None
        elif tag == "table" and self._table_depth:
            self._table_depth -= 1
            if self._table_depth == 0 and self._current_table is not None:
                self.tables.append(self._current_table)
                self._current_table = None

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        value = clean(data)
        if value:
            self.text_parts.append(value)
            if self._cell is not None:
                self._cell.append(value)


def number(value: str) -> int | None:
    match = re.search(r"\d[\d,]*", value)
    return int(match.group(0).replace(",", "")) if match else None


def extract_summary(text: str) -> dict:
    summary: dict[str, int | str | None] = {}
    patterns = {
        "today_pageviews": r"Today\s+Pageviews\s+([\d,]+)",
        "yesterday_pageviews": r"Yesterday\s+([\d,]+)",
        "last_7_days_pageviews": r"Last\s+7\s+days\s+([\d,]+)",
        "previous_7_days_pageviews": r"Previous\s+Period\s+([\d,]+)",
        "last_30_days_pageviews": r"Last\s+30\s+days\s+([\d,]+)",
        "previous_30_days_pageviews": r"Previous\s+Period\s+[\d,]+\s+[^|]+\|\s*Last\s+30",
        "total_pageviews": r"Total\s+Pageviews\s+([\d,]+)",
        "total_visits": r"([\d,]+)\s+total\s+visits\s+for",
    }
    for key, pattern in patterns.items():
        if key == "previous_30_days_pageviews":
            continue
        match = re.search(pattern, text, re.IGNORECASE)
        summary[key] = number(match.group(1)) if match else None

    # Capture the second "Previous Period" value, which follows the 30-day block.
    periods = re.findall(r"Previous\s+Period\s+([\d,]+)", text, re.IGNORECASE)
    summary["previous_30_days_pageviews"] = number(periods[1]) if len(periods) > 1 else None

    update = re.search(r"Last\s+update:\s*([^|]+)", text, re.IGNORECASE)
    summary["source_last_updated"] = clean(update.group(1)) if update else None
    return summary


def extract_geo_tables(tables: list[list[list[str]]]) -> tuple[list[dict], list[dict]]:
    countries: list[dict] = []
    locations: list[dict] = []
    for table in tables:
        header_idx = next(
            (i for i, row in enumerate(table)
             if len(row) >= 4 and clean(row[0]).lower() == "country"
             and any("visits" == c.lower() for c in row)),
            None,
        )
        if header_idx is None:
            continue
        headers = [clean(x).lower() for x in table[header_idx]]
        for row in table[header_idx + 1:]:
            if len(row) < 4:
                continue
            # Country aggregate rows have the country name in column zero.
            country = clean(row[0])
            if country and country.lower() not in {"top locations", "load more"}:
                visits_idx = next((i for i, h in enumerate(headers) if h == "visits"), 2)
                uniques_idx = next((i for i, h in enumerate(headers) if h == "uniques"), 3)
                depth_idx = next((i for i, h in enumerate(headers) if "visit depth" in h), 4)
                if visits_idx < len(row):
                    countries.append({
                        "country": country,
                        "locations": row[1] if len(row) > 1 else None,
                        "visits": number(row[visits_idx]),
                        "uniques": number(row[uniques_idx]) if uniques_idx < len(row) else None,
                        "visit_depth": row[depth_idx] if depth_idx < len(row) else None,
                        "last_visit": row[-1] or None,
                    })
            # The city table follows the "Top locations" label. Its first cell
            # is often blank; the second cell contains "City, Region".
            elif country.lower() == "top locations":
                continue
        # The page's location rows can be in a separate table with no header.
    # Extract city rows from visible text as a fallback for the public page's
    # compact "Top locations | Locations | Visits | Uniques | Visit Depth" table.
    return countries, locations


def main() -> None:
    if not PAGE_URL.startswith("https://mapmyvisitors.com/web/"):
        raise ValueError("MAPMYVISITORS_PAGE_URL must be a MapMyVisitors /web/ page URL.")

    request = urllib.request.Request(
        PAGE_URL,
        headers={"User-Agent": "Mozilla/5.0 (compatible; visitor-stats-extractor/1.0)", "Accept": "text/html"},
    )
    with urllib.request.urlopen(request, timeout=45) as response:
        html = response.read().decode("utf-8", errors="replace")

    parser = PageParser()
    parser.feed(html)
    text = clean(" ".join(parser.text_parts))
    summary = extract_summary(text)
    countries, locations = extract_geo_tables(parser.tables)

    # Refuse to publish a misleading empty snapshot if the provider changes its page.
    # The homepage shows total pageviews, so that value is required.
    if summary["total_pageviews"] is None:
        raise RuntimeError("Could not find total pageviews; MapMyVisitors page layout may have changed.")

    payload = {
        "source": "MapMyVisitors",
        "source_url": PAGE_URL,
        "last_updated": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "summary": summary,
        "countries": countries,
        "locations": locations,
        "notes": [
            "Public-page extraction; fields absent from the public HTML are null or omitted.",
            "Raw visitor IP addresses and other per-visitor identifiers are not stored.",
            "The provider's public page may paginate or lazy-load detailed location rows.",
        ],
    }

    JSON_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    JSON_OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Keep the compact YAML file compatible with the existing homepage counter.
    visits = summary["total_visits"]
    pageviews = summary["total_pageviews"]
    regions = len(countries)
    yaml = (
        "# Aggregate visitor statistics extracted from MapMyVisitors.\n"
        f"visits: {visits if visits is not None else 0}\n"
        f"pageviews: {pageviews if pageviews is not None else 0}\n"
        f"regions: {regions}\n"
        f'last_updated: "{payload["last_updated"]}"\n'
        'source: "MapMyVisitors"\n'
    )
    YAML_OUTPUT.write_text(yaml, encoding="utf-8")
    print(
        "Extracted MapMyVisitors statistics: "
        f"visits={visits}, pageviews={pageviews}, countries={len(countries)}"
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise
