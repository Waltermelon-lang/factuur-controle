from __future__ import annotations

import importlib.util
from typing import Any

import pytest

from invoice_check import messages
from invoice_check.config import DATA_DIR
from invoice_check.rules.standards import (
    CITATION,
    WithdrawnStandards,
    check_standards,
    load_withdrawn,
)
from tests.conftest import ROOT, line, make_invoice

TABLE = WithdrawnStandards({"ISO 9001:2015": ("ISO 9001:2026",), "ISO 1234:1990": ()})


def references(text: str) -> list[str]:
    return [m["reference"] for m in CITATION.finditer(text)]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("volgens NEN-EN-ISO 9001:2015", ["ISO 9001:2015"]),
        ("nach DIN EN ISO/IEC 17025:2017", ["ISO/IEC 17025:2017"]),
        ("ISO 9001:2015/Amd 1:2024", ["ISO 9001:2015"]),
        ("ISO 3834-2:2021 und ISO 9712:2012", ["ISO 3834-2:2021", "ISO 9712:2012"]),
        ("ISO 9001 zonder jaartal", []),  # no year: the version cannot be judged
        ("NEN 3140:2018 en DIN EN 13445-5", []),  # not ISO: not covered
        ("ISO 9001:20151", []),
    ],
)
def test_citations(text: str, expected: list[str]) -> None:
    assert references(text) == expected


def findings_for(*texts: str, note: str | None = None) -> list[Any]:
    lines = [line("1", "10.00", "10.00", text=t) for t in texts]
    invoice = make_invoice(
        lines=lines, subtotal="10.00", vat_total="2.10", total="12.10", note=note
    )
    return check_standards(invoice, TABLE)


def test_withdrawn_standard_needs_review_with_its_replacement() -> None:
    [finding] = findings_for("Audit volgens NEN-EN-ISO 9001:2015")
    assert (finding.code, finding.severity, finding.field) == (
        "STANDARD_WITHDRAWN",
        "review",
        "lines[0].description",
    )
    assert finding.params == {
        "cited": "NEN-EN-ISO 9001:2015",
        "reference": "ISO 9001:2015",
        "replaced_by": "ISO 9001:2026",
    }


def test_current_standard_and_repeats() -> None:
    assert findings_for("Audit volgens ISO 9001:2026") == []
    assert len(findings_for("ISO 9001:2015, ISO9001:2015")) == 1  # once per field
    assert [f.field for f in findings_for("ISO 9001:2015", note="zie ISO 9001:2015")] == [
        "lines[0].description",
        "note",
    ]


def test_messages() -> None:
    [replaced] = findings_for("Audit volgens NEN-EN-ISO 9001:2015")
    assert messages.render(replaced, "nl") == (
        "In regel 1 staat NEN-EN-ISO 9001:2015. ISO heeft ISO 9001:2015 ingetrokken "
        "(vervangen door ISO 9001:2026). Controleer of de oude versie bewust is genoemd, "
        "bijvoorbeeld in een overgangsperiode."
    )
    [gone] = findings_for("Toets volgens ISO 1234:1990")
    assert messages.render(gone, "en").startswith(
        "Line 1 cites ISO 1234:1990. ISO has withdrawn ISO 1234:1990. Check"
    )


def test_shipped_table() -> None:
    # Pins real entries, so a broken parser or an empty table cannot pass silently.
    table = load_withdrawn(DATA_DIR)
    assert len(table) > 20_000
    assert table.entries["ISO 9001:2015"] == ("ISO 9001:2026",)
    assert table.entries["ISO/IEC 17020:2012"] == ("ISO/IEC 17020:2026",)
    assert "ISO/IEC 17025:2017" not in table.entries
    assert "ISO 11731:2017" not in table.entries  # cited by the approved example 01


def _build_script() -> Any:
    spec = importlib.util.spec_from_file_location("build", ROOT / "scripts/build_iso_withdrawn.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_build_follows_withdrawn_chains_and_skips_drafts() -> None:
    build = _build_script()
    by_id = {
        1: {"reference": "ISO 1:2000", "currentStage": 9599, "replacedBy": [2]},
        2: {"reference": "ISO 1:2010", "currentStage": 9599, "replacedBy": [3, 4]},
        3: {"reference": "ISO 1:2020", "currentStage": 9093, "replacedBy": [5]},
        4: {"reference": "ISO/DIS 1", "currentStage": 4020, "replacedBy": None},
        5: {"reference": "ISO/DIS 1.2", "currentStage": 4020, "replacedBy": None},
    }
    assert build.current_versions(by_id[1], by_id) == ["ISO 1:2020"]
    assert build.current_versions(by_id[3], by_id) == []  # not withdrawn: a draft is no replacement


def test_later_references_after_a_repeat_are_still_checked() -> None:
    table = WithdrawnStandards({**TABLE.entries, "ISO 14001:2015": ("ISO 14001:2026",)})
    lines = [line("1", "10.00", "10.00", text="ISO 9001:2015, ISO 9001:2015 en ISO 14001:2015")]
    invoice = make_invoice(lines=lines, subtotal="10.00", vat_total="2.10", total="12.10")
    found = [f.params["reference"] for f in check_standards(invoice, table)]
    assert found == ["ISO 9001:2015", "ISO 14001:2015"]


def test_reference_without_space_is_normalised() -> None:
    [finding] = findings_for("Audit volgens ISO9001:2015")
    assert finding.params["reference"] == "ISO 9001:2015"


def test_several_successors_are_all_named() -> None:
    split = WithdrawnStandards({"ISO 1234:1990": ("ISO 1234-1:2020", "ISO 1234-2:2020")})
    lines = [line("1", "10.00", "10.00", text="Toets volgens ISO 1234:1990")]
    invoice = make_invoice(lines=lines, subtotal="10.00", vat_total="2.10", total="12.10")
    [finding] = check_standards(invoice, split)
    assert finding.params["replaced_by"] == "ISO 1234-1:2020 / ISO 1234-2:2020"


def test_every_withdrawn_reference_can_be_cited() -> None:
    """The citation pattern covers every reference form in ISO's data, and the lookup is
    unambiguous: each key, as written and in lower case, finds itself."""
    table = load_withdrawn(DATA_DIR)
    missed = [
        ref for ref in table.entries if not (m := CITATION.fullmatch(ref)) or m["reference"] != ref
    ]
    assert missed == []
    assert len({k.replace(" ", "").upper() for k in table.entries}) == len(table)
    assert all(table.find(ref.lower()) == ref for ref in table.entries)


@pytest.mark.parametrize(
    ("text", "reference"),
    [
        ("Certificatie volgens ISO/IEC Guide 65:1996", "ISO/IEC Guide 65:1996"),
        ("Audit volgens ISO/IEC TS 17021-2:2012", "ISO/IEC TS 17021-2:2012"),
        ("Audit volgens iso 9001:2015", "ISO 9001:2015"),
        ("Risicoanalyse volgens IEC 31010:2009", "IEC 31010:2009"),
    ],
)
def test_other_reference_forms_and_case(text: str, reference: str) -> None:
    table = load_withdrawn(DATA_DIR)
    [finding] = check_standards(make_invoice(note=text), table)
    assert finding.params["reference"] == reference


def test_dutch_en_is_not_a_prefix() -> None:
    [finding] = check_standards(make_invoice(note="Keuring en ISO 9001:2015"), TABLE)
    assert finding.params["cited"] == "ISO 9001:2015"
