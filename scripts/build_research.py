#!/usr/bin/env python3
"""Validate data/research.yaml and generate the website JSON catalog."""
from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "research.yaml"
OUTPUT = ROOT / "data" / "research.json"
AREAS = {"bandits_rl", "causal_ai", "genai", "aiops"}

def fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)

def validate(data: dict) -> None:
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        fail("research.yaml must define schema_version: 1")
    areas = data.get("research_areas")
    if not isinstance(areas, list) or {item.get("id") for item in areas} != AREAS:
        fail("research_areas must define bandits_rl, causal_ai, genai, and aiops")
    for section, required in (
        ("publications", {"id", "title", "year", "type", "authors", "venue", "topics"}),
        ("patents", {"id", "title", "year", "topics", "hvp"}),
    ):
        entries = data.get(section)
        if not isinstance(entries, list):
            fail(f"{section} must be a list")
        ids, titles = set(), set()
        for index, item in enumerate(entries, 1):
            where = f"{section}[{index}]"
            if not isinstance(item, dict):
                fail(f"{where} must be a mapping")
            missing = required - item.keys()
            if missing:
                fail(f"{where} missing fields: {', '.join(sorted(missing))}")
            if not isinstance(item["title"], str) or not item["title"].strip():
                fail(f"{where}.title is required")
            if not isinstance(item["year"], int) or not 1900 <= item["year"] <= 2100:
                fail(f"{where}.year is invalid")
            if not isinstance(item["topics"], list) or not item["topics"]:
                fail(f"{where}.topics must be a non-empty list")
            unknown = set(item["topics"]) - AREAS
            if unknown:
                fail(f"{where} has unknown topics: {', '.join(sorted(unknown))}")
            if item["id"] in ids:
                fail(f"duplicate {section} id: {item['id']}")
            ids.add(item["id"])
            normalized = re.sub(r"[^a-z0-9]+", "", item["title"].lower())
            if normalized in titles:
                fail(f"duplicate {section} title: {item['title']}")
            titles.add(normalized)
            if section == "publications":
                if item["type"] not in {"journal", "conference", "thesis"}:
                    fail(f"{where}.type is invalid")
                if not isinstance(item["authors"], str) or not item["authors"].strip():
                    fail(f"{where}.authors is required")
            elif not isinstance(item["hvp"], bool):
                fail(f"{where}.hvp must be boolean")

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="verify JSON matches the YAML source")
    args = parser.parse_args()
    try:
        data = yaml.safe_load(SOURCE.read_text(encoding="utf-8"))
    except Exception as exc:
        fail(f"cannot parse YAML: {exc}")
    validate(data)
    generated = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != generated:
            fail("data/research.json is stale; run python scripts/build_research.py")
        page = (ROOT / "index.html").read_text(encoding="utf-8")
        if "data/research.json" not in page or "const PUBLICATIONS = [" in page or "const PATENTS = [" in page:
            fail("index.html must load the JSON catalog; do not add inline paper/patent arrays")
        print(f"OK: {len(data['publications'])} publications and {len(data['patents'])} patents.")
    else:
        OUTPUT.write_text(generated, encoding="utf-8")
        print(f"Generated data/research.json ({len(data['publications'])} publications, {len(data['patents'])} patents).")

if __name__ == "__main__":
    main()
