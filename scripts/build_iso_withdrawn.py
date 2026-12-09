"""Build the withdrawn-ISO-standards table from ISO Open Data (ADR-0009).

    uv run python scripts/build_iso_withdrawn.py               # download the latest dataset
    uv run python scripts/build_iso_withdrawn.py iso.jsonl     # or use a downloaded copy

Source: the `iso_deliverables_metadata` dataset (JSON Lines, about 80 MB, updated daily),
https://www.iso.org/open-data.html, licensed under ODC-By v1.0. The output keeps only
what the check needs: each withdrawn reference and the version(s) now in force.

A record's `replacedBy` can point to another withdrawn version (follow it) or to a draft
that is not published yet (not a replacement). Stage codes: 60.60 published,
90.xx under review, 95.20 to 95.92 withdrawal in progress (all still in force), 95.99 withdrawn.
"""

from __future__ import annotations

import json
import sys
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

URL = (
    "https://isopublicstorageprod.blob.core.windows.net/opendata/_latest/"
    "iso_deliverables_metadata/json/iso_deliverables_metadata.jsonl"
)
OUT = Path(__file__).resolve().parents[1] / "src/invoice_check/data/standards/iso_withdrawn.tsv"
PUBLISHED, WITHDRAWN = 6060, 9599


def in_force(stage: int | None) -> bool:
    return stage is not None and PUBLISHED <= stage < WITHDRAWN


def current_versions(record: dict[str, Any], by_id: dict[int, dict[str, Any]]) -> list[str]:
    found: list[str] = []
    seen: set[int] = set()
    todo = list(record.get("replacedBy") or [])
    while todo:
        rid = todo.pop(0)
        nxt = by_id.get(rid)
        if rid in seen or nxt is None:
            continue
        seen.add(rid)
        if nxt["currentStage"] == WITHDRAWN:
            todo.extend(nxt.get("replacedBy") or [])
        elif in_force(nxt["currentStage"]) and nxt["reference"] not in found:
            found.append(nxt["reference"])
    return found


def main() -> None:
    source = sys.argv[1] if len(sys.argv) > 1 else URL
    if source.startswith("https://"):
        with urllib.request.urlopen(source, timeout=300) as response:
            lines = response.read().decode("utf-8").splitlines()
    else:
        lines = Path(source).read_text(encoding="utf-8").splitlines()
    records = [json.loads(line) for line in lines if line.strip()]
    by_id = {r["id"]: r for r in records}

    table: dict[str, list[str]] = {}
    for r in records:
        ref = r["reference"]
        if r["currentStage"] != WITHDRAWN or r.get("supplementType") or ":" not in ref:
            continue
        for version in current_versions(r, by_id):
            table.setdefault(ref, [])
            if version not in table[ref]:
                table[ref].append(version)
        table.setdefault(ref, [])

    today = datetime.now(UTC).date().isoformat()
    header = [
        "# Withdrawn ISO deliverables and the version(s) now in force (empty: none).",
        "# This work is based on the iso_deliverables_metadata dataset from ISO Open Data,",
        "# licensed under ODC Attribution License (ODC-By) v1.0.",
        "# https://www.iso.org/open-data.html · https://opendatacommons.org/licenses/by/1-0/",
        f"# Built {today} by scripts/build_iso_withdrawn.py from {len(records)} records.",
    ]
    rows = [f"{ref}\t{' | '.join(table[ref])}" for ref in sorted(table)]
    OUT.write_text("\n".join(header + rows) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(rows)} withdrawn references -> {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
