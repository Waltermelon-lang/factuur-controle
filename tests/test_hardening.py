"""Input and resource boundaries: odd input, oversized text, bad data, what gets logged."""

from __future__ import annotations

import logging
import shutil
import time
import unicodedata
from itertools import cycle
from pathlib import Path

import pytest
from pydantic import ValidationError

from invoice_check.config import DATA_DIR, Settings
from invoice_check.engine import prepare, run_checks
from invoice_check.llm import LanguageModelError
from invoice_check.models import Invoice
from invoice_check.spelling.dictionary import _splits, find_candidates, load_glossary
from invoice_check.spelling.judge import judge
from tests.conftest import line, load_example, make_invoice


def codes(invoice: Invoice, settings: Settings) -> list[str]:
    return [f.code for f in run_checks(invoice, settings, None).findings]


@pytest.mark.parametrize(
    "po",
    ["PO-2026-" + "".join(chr(base + d) for d in (0, 0, 0, 4, 2)) for base in (0xFF10, 0x0660)],
    ids=["full-width digits", "Arabic-Indic digits"],
)
def test_po_digits_must_be_ascii(po: str, settings: Settings) -> None:
    assert codes(make_invoice(purchase_order_reference=po), settings) == ["PO_FORMAT_INVALID"]


def test_invoice_date_without_known_vat_rates_needs_review(settings: Settings) -> None:
    result = run_checks(make_invoice(issue_date="1990-01-01"), settings, None, "en")
    assert [f.code for f in result.findings] == ["VAT_RATES_UNKNOWN_FOR_DATE"]
    assert result.findings[0].message == (
        "No VAT rates are known for the invoice date 1990-01-01. Have the VAT checked manually."
    )


def test_many_unknown_words_are_capped_and_reported(settings: Settings) -> None:
    gibberish = " ".join("".join(chr(97 + (i * 7 + k) % 26) for k in range(9)) for i in range(400))
    invoice = make_invoice(note=gibberish[:2000])
    started = time.perf_counter()
    found = codes(invoice, settings)
    elapsed = time.perf_counter() - started
    assert found.count("TYPO_SUSPECTED") == settings.max_typo_candidates
    assert found[-1] == "TOO_MANY_UNKNOWN_WORDS"
    assert elapsed < 30, f"{elapsed:.1f} s"


def test_candidate_limit_per_field(settings: Settings) -> None:
    glossary = load_glossary(settings.data_dir / "glossary")
    text = "qwrtzpklm bxcvnmlkj zzxqwvbnm"
    assert len(find_candidates("note", text, glossary, limit=2)) == 2


def test_line_description_is_bounded() -> None:
    with pytest.raises(ValueError, match="at most 1000"):
        make_invoice(
            lines=[
                {
                    **load_example("01-approved-municipality").lines[0].model_dump(),
                    "description": "x" * 1001,
                }
            ]
        )


class FailingModel:
    provider, model = "stub", "stub"

    def complete_json(self, *_: object, **__: object) -> dict:
        raise LanguageModelError("ConnectTimeout: timed out")


def test_model_failure_is_logged_without_invoice_text(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    glossary = load_glossary(settings.data_dir / "glossary")
    candidates = find_candidates("note", "Werkzaamheiden geheim-klantnaam", glossary)
    with caplog.at_level(logging.WARNING):
        assert judge(FailingModel(), candidates) is None
    assert "ConnectTimeout" in caplog.text
    assert "Werkzaamheiden" not in caplog.text


def test_bad_reference_data_stops_the_service_at_startup(tmp_path: Path) -> None:
    data = tmp_path / "data"
    shutil.copytree(DATA_DIR, data)
    (data / "customers.yaml").write_text(
        "- {id: C-1, name: X, country: NL, po_pattern: '^PO-[0-9]{5}$', po_example: PO-1}\n",
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="does not match po_pattern"):
        prepare(Settings(data_dir=data))


def test_same_invoice_same_result(settings: Settings) -> None:
    """Checks have no side effects, so a retried request is harmless (idempotent)."""
    invoice = load_example("03-rejected-po-format-and-typos")
    first, second = (run_checks(invoice, settings, None) for _ in range(2))
    assert first.check_id != second.check_id
    volatile = {"check_id", "duration_ms"}
    assert first.model_dump(exclude=volatile) == second.model_dump(exclude=volatile)


def test_each_check_is_logged_without_invoice_text(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    invoice = load_example("03-rejected-po-format-and-typos")
    with caplog.at_level(logging.INFO, logger="invoice_check.engine"):
        result = run_checks(invoice, settings, None)
    assert f"check_id={result.check_id}" in caplog.text
    assert "codes=PO_FORMAT_INVALID,STANDARD_WITHDRAWN,TYPO_SUSPECTED,TYPO_SUSPECTED" in caplog.text
    assert "kallibratie" not in caplog.text and "Noordhaven" not in caplog.text


def test_compound_cache_is_bounded() -> None:
    assert _splits.cache_info().maxsize == 20_000


def test_decomposed_unicode_is_normalised_at_the_boundary(settings: Settings) -> None:
    composed = "Prüfung der Anlage durchgeführt"
    decomposed = unicodedata.normalize("NFD", composed)
    assert decomposed != composed
    invoice = make_invoice(note=decomposed)
    assert invoice.note == composed
    assert codes(invoice, settings) == []


@pytest.mark.parametrize(
    "field",
    ["invoice_number", "customer_id", "purchase_order_reference", "vat_exemption_reason"],
)
def test_single_line_fields_reject_line_breaks(field: str) -> None:
    with pytest.raises(ValidationError, match="should match pattern"):
        make_invoice(**{field: "F-1\nINFO forged log line"})


def test_single_line_fields_are_bounded() -> None:
    with pytest.raises(ValidationError, match="at most 64"):
        make_invoice(invoice_number="A" * 65)


def test_free_text_keeps_line_breaks(settings: Settings) -> None:
    invoice = make_invoice(note="Regel een\nRegel twee")
    assert invoice.note == "Regel een\nRegel twee"


def test_text_in_capitals_is_still_checked(settings: Settings) -> None:
    invoice = make_invoice(note="KALLIBRATIE VAN HET DRUKVAT")
    [finding] = run_checks(invoice, settings, None).findings
    assert (finding.code, finding.params["word"], finding.suggestion) == (
        "TYPO_SUSPECTED",
        "KALLIBRATIE",
        "KALIBRATIE",
    )
    assert codes(make_invoice(note="Rapport NDO en BTW"), settings) == []  # short acronyms


def test_a_word_attached_to_a_number_is_still_checked(settings: Settings) -> None:
    invoice = make_invoice(note="Kallibratie-2 uitgevoerd, werkzaamheiden/3")
    words = [f.params["word"] for f in run_checks(invoice, settings, None).findings]
    assert words == ["Kallibratie", "werkzaamheiden"]


def test_customer_number_cannot_borrow_another_customers_po_rule(settings: Settings) -> None:
    # Gemeente Waterveld requires a PO; customer C-1003 (a bakery) does not.
    invoice = make_invoice(purchase_order_reference=None, customer_id="C-1003")
    assert codes(invoice, settings) == ["CUSTOMER_MISMATCH"]


def test_valid_compounds_cannot_hold_a_worker(settings: Settings) -> None:
    """Thousands of distinct valid compounds: each costs a lookup, so the word budget
    bounds the work, and the clerk is told the text was not fully checked."""
    parts = [
        "rapport",
        "inspectie",
        "verslag",
        "dossier",
        "planning",
        "controle",
        "onderhoud",
        "keuring",
        "meting",
        "analyse",
        "toets",
        "proef",
        "monster",
        "advies",
        "audit",
    ]
    words = cycle(f"{a}{b}{c}" for a in parts for b in parts for c in parts if len({a, b, c}) == 3)
    lines = []
    for _ in range(200):
        text, chunk = "", next(words)
        while len(text) + len(chunk) + 1 <= 1000:
            text, chunk = f"{text} {chunk}".strip(), next(words)
        lines.append(line("1", "1.00", "1.00", text=text))
    invoice = make_invoice(lines=lines, subtotal="200.00", vat_total="42.00", total="242.00")
    started = time.perf_counter()
    found = codes(invoice, settings)
    elapsed = time.perf_counter() - started
    assert elapsed < 10, f"{elapsed:.1f} s"
    assert found[-1] in {"TEXT_TOO_LONG_TO_CHECK", "TOO_MANY_UNKNOWN_WORDS"}


@pytest.mark.parametrize(
    "buyer", ["GEMEENTE WATERVELD", "Gemeente  Waterveld ", " gemeente waterveld"]
)
def test_buyer_name_ignores_case_and_spacing(buyer: str, settings: Settings) -> None:
    invoice = load_example("01-approved-municipality")
    renamed = invoice.model_copy(update={"buyer": invoice.buyer.model_copy(update={"name": buyer})})
    assert codes(renamed, settings) == []


def test_buyer_in_another_country_is_a_mismatch(settings: Settings) -> None:
    invoice = load_example("01-approved-municipality")
    moved = invoice.model_copy(update={"buyer": invoice.buyer.model_copy(update={"country": "BE"})})
    assert codes(moved, settings) == ["CUSTOMER_MISMATCH"]
