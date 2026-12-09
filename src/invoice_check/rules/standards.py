"""Withdrawn ISO standards cited on the invoice (ADR-0009).

A correctly spelled standard can still be wrong: "NEN-EN-ISO 9001:2015" was withdrawn
when ISO 9001:2026 was published. A spell checker cannot see that and a language
model's knowledge stops at its training date, so this is a lookup in ISO's own
open data (scripts/build_iso_withdrawn.py), refreshed by re-running the script.

Only the ISO part of a citation is checked ("NEN-EN-ISO 9001:2015" -> "ISO 9001:2015"),
and only when it carries a year. National adoptions (NEN, DIN, EN) usually keep the ISO
year, but not always, and a withdrawn version can still be agreed during a transition
period. Hence severity "review": a person decides, the rule only points it out.
Purely national or European standards (NEN 3140, DIN EN 13445) are not covered:
their status is only available from paid services (NEN Connect, DIN Media).
"""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path

from invoice_check.models import Finding, Invoice, Severity

# Optional national/European prefixes (case-sensitive, so the Dutch "en" is not one), then
# a reference in any form ISO's data uses, in any case: ISO 9001:2015, ISO/IEC 17025:2017,
# ISO/IEC TS 17021-2:2012, ISO/IEC Guide 65:1996, ISO/R 123:1959, IEC 31010:2009,
# IWA 1:2005, ISO 105-E01:2013. A test checks that every key in the table is matched.
CITATION = re.compile(
    r"\b(?:(?:NEN|EN|DIN|BS|NF|ÖNORM|SN|UNE|UNI|NBN)[\s-]+)*"
    r"(?P<reference>(?i:(?:ISO|IEC|IWA)(?:/[A-Z0-9]+)*(?:\s+(?:TS|TR|PAS|ISP|Guide))?"
    r"\s?[A-Z]?\d+(?:-[A-Z0-9]+)*:\d{4}))(?!\d)"
)


def _key(reference: str) -> str:
    """Spacing and case do not matter: "iso9001:2015" finds "ISO 9001:2015"."""
    return re.sub(r"\s+", "", reference).upper()


class WithdrawnStandards:
    """Withdrawn references and the version(s) now in force, with a lookup index."""

    def __init__(self, entries: dict[str, tuple[str, ...]]) -> None:
        self.entries = entries
        self._index = {_key(reference): reference for reference in entries}

    def __len__(self) -> int:
        return len(self.entries)

    def find(self, cited: str) -> str | None:
        """The withdrawn reference as ISO writes it, or None if `cited` is not withdrawn."""
        return self._index.get(_key(cited))


@cache
def load_withdrawn(data_dir: Path) -> WithdrawnStandards:
    entries: dict[str, tuple[str, ...]] = {}
    path = data_dir / "standards" / "iso_withdrawn.tsv"
    for line in path.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            reference, _, current = line.partition("\t")
            entries[reference] = tuple(v for v in current.split(" | ") if v)
    return WithdrawnStandards(entries)


def check_standards(invoice: Invoice, withdrawn: WithdrawnStandards) -> list[Finding]:
    findings: list[Finding] = []
    for field, text in invoice.text_fields():
        seen: set[str] = set()
        for match in CITATION.finditer(text):
            reference = withdrawn.find(match["reference"])
            if reference is None or reference in seen:
                continue
            seen.add(reference)
            findings.append(
                Finding(
                    code="STANDARD_WITHDRAWN",
                    severity=Severity.REVIEW,
                    field=field,
                    params={
                        "cited": match.group(0),
                        "reference": reference,
                        "replaced_by": " / ".join(withdrawn.entries[reference]),
                    },
                )
            )
    return findings
