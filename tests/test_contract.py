"""The finding contract, one case per code: field, parameters and the clerk's message.

Integrators rely on `code` and `field` (ADR-0008); clerks read `message`. The expected
values are written by hand from the base invoice (example 01: lines 740.00 + 191.00 +
45.00 = 976.00, VAT 21% = 204.96, total 1,180.96), not generated from the code, so a
wrong line number or a renamed parameter fails here. Errors sit on line 2 or 3 on
purpose, so an off-by-one in a line number cannot pass.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest

from invoice_check import messages
from invoice_check.config import Settings
from invoice_check.engine import run_checks
from invoice_check.models import Invoice
from tests.conftest import EXAMPLES

Edit = Callable[[dict[str, Any]], None]


def base() -> dict[str, Any]:
    return json.loads((EXAMPLES / "01-approved-municipality.json").read_text(encoding="utf-8"))


def amounts(vat_total: str, total: str, subtotal: str = "976.00") -> Edit:
    return lambda inv: inv.update(subtotal=subtotal, vat_total=vat_total, total=total)


def apply(*edits: Edit) -> Invoice:
    invoice = base()
    for edit in edits:
        edit(invoice)
    return Invoice.model_validate(invoice)


def line(index: int, **changes: str) -> Edit:
    return lambda inv: inv["lines"][index].update(changes)


def put(**changes: Any) -> Edit:
    return lambda inv: inv.update(changes)


# (name, edits, code, field, params that must be present, English message)
CASES: list[tuple[str, list[Edit], str, str, dict[str, Any], str]] = [
    (
        "line total",
        [line(1, line_total="190.00"), amounts("204.75", "1179.75", subtotal="975.00")],
        "LINE_TOTAL_MISMATCH",
        "lines[1].line_total",
        {"line": 2},
        "Line 2: the line amount is wrong. 2 × €95.50 = €191.00, but the invoice says €190.00.",
    ),
    (
        "subtotal",
        [amounts("204.96", "1181.96", subtotal="977.00")],
        "SUBTOTAL_MISMATCH",
        "subtotal",
        {},
        "The subtotal is wrong: the line amounts add up to €976.00, but the invoice says €977.00.",
    ),
    (
        "vat total",
        [amounts("205.00", "1181.00")],
        "VAT_TOTAL_MISMATCH",
        "vat_total",
        {},
        "The VAT amount is wrong: expected €204.96, the invoice says €205.00.",
    ),
    (
        "total",
        [amounts("204.96", "1189.96")],
        "TOTAL_MISMATCH",
        "total",
        {},
        "The total is wrong: subtotal €976.00 + VAT €204.96 = €1,180.96, "
        "but the invoice says €1,189.96.",
    ),
    (
        "old rate",
        [line(2, vat_rate="19"), amounts("204.06", "1180.06")],
        "VAT_RATE_INVALID",
        "lines[2].vat_rate",
        {"line": 3},
        "Line 3: 19% is not a valid Dutch VAT rate on 2026-12-01. Valid rates: 21%, 9%.",
    ),
    (
        "rate on exempt line",
        [line(1, vat_category="E"), put(vat_exemption_reason="Vrijgesteld, art. 11 Wet OB")],
        "VAT_RATE_NOT_ZERO",
        "lines[1].vat_rate",
        {"line": 2, "category": "E"},
        "Line 2: VAT category 'exempt' requires 0% VAT, but the line says 21%.",
    ),
    (
        "exemption reason",
        [line(1, vat_category="E", vat_rate="0"), amounts("164.85", "1140.85")],
        "VAT_EXEMPTION_REASON_MISSING",
        "vat_exemption_reason",
        {"category": "E"},
        "The reason for the VAT exemption or reverse charge is missing "
        "(for example 'reverse charge'). It is mandatory.",
    ),
    (
        "reverse charge to a Dutch customer",
        [
            line(1, vat_category="AE", vat_rate="0"),
            amounts("164.85", "1140.85"),
            put(vat_exemption_reason="btw verlegd"),
        ],
        "REVERSE_CHARGE_NOT_APPLICABLE",
        "buyer.country",
        {"buyer_country": "NL", "seller_country": "NL"},
        "Reverse charge only applies to a business customer in another EU country. "
        "This customer is in NL.",
    ),
    (
        "reverse charge without VAT number",
        [
            line(1, vat_category="AE", vat_rate="0"),
            amounts("164.85", "1140.85"),
            put(vat_exemption_reason="btw verlegd"),
            put(customer_id="C-2001", purchase_order_reference="RW-004711"),
            lambda inv: inv["buyer"].update(
                name="Rheinwerk Anlagenbau GmbH", country="DE", vat_id=None
            ),
        ],
        "BUYER_VAT_ID_MISSING",
        "buyer.vat_id",
        {},
        "With reverse charge, the customer's VAT number must be on the invoice. It is missing.",
    ),
    (
        "German seller",
        [lambda inv: inv["seller"].update(country="DE")],
        "VAT_RULES_UNSUPPORTED",
        "seller.country",
        {"country": "DE"},
        "VAT rules for a seller in DE are not checked automatically yet. "
        "Have the VAT checked manually.",
    ),
    (
        "date before the rate table",
        [put(issue_date="1990-01-01")],
        "VAT_RATES_UNKNOWN_FOR_DATE",
        "issue_date",
        {},
        "No VAT rates are known for the invoice date 1990-01-01. Have the VAT checked manually.",
    ),
    (
        "unknown customer",
        [put(customer_id="C-0000")],
        "CUSTOMER_UNKNOWN",
        "customer_id",
        {"customer_id": "C-0000"},
        "Customer 'C-0000' is unknown, so the PO requirements cannot be checked. "
        "Check the customer number.",
    ),
    (
        "customer number and buyer disagree",
        [put(customer_id="C-1003")],
        "CUSTOMER_MISMATCH",
        "buyer",
        {"customer_id": "C-1003", "buyer": "Gemeente Waterveld"},
        "Customer number C-1003 belongs to Bakkerij De Korenschoof (NL), but the buyer on the "
        "invoice is Gemeente Waterveld (NL). Check the customer number and the buyer.",
    ),
    (
        "missing PO",
        [put(purchase_order_reference=None)],
        "PO_MISSING",
        "purchase_order_reference",
        {"example": "PO-2026-00042"},
        "Gemeente Waterveld requires a PO number on the invoice, but it is missing. "
        "Example of the required format: PO-2026-00042.",
    ),
    (
        "PO format",
        [put(purchase_order_reference="PO-2026-42")],
        "PO_FORMAT_INVALID",
        "purchase_order_reference",
        {"actual": "PO-2026-42", "example": "PO-2026-00042"},
        "PO number 'PO-2026-42' is not in the format Gemeente Waterveld requires. "
        "Example of the required format: PO-2026-00042.",
    ),
    (
        "withdrawn standard",
        [line(2, description="Voorrijkosten volgens ISO 9001:2015")],
        "STANDARD_WITHDRAWN",
        "lines[2].description",
        {"reference": "ISO 9001:2015", "replaced_by": "ISO 9001:2026"},
        "Line 3 cites ISO 9001:2015. ISO has withdrawn ISO 9001:2015 (replaced by ISO 9001:2026). "
        "Check whether the old version is intended, for example during a transition period.",
    ),
    (
        "possible typo",
        [line(1, description="Jaarlijkse kallibratie")],
        "TYPO_SUSPECTED",
        "lines[1].description",
        {"word": "kallibratie"},
        "Possible typo in line 2: 'kallibratie' (did you mean 'kalibratie'?). "
        "Please check this word.",
    ),
]


@pytest.mark.parametrize(
    ("edits", "code", "field", "params", "message"),
    [case[1:] for case in CASES],
    ids=[case[0] for case in CASES],
)
def test_finding_contract(
    edits: list[Edit],
    code: str,
    field: str,
    params: dict[str, Any],
    message: str,
    settings: Settings,
) -> None:
    result = run_checks(apply(*edits), settings, None, "en")
    assert [(f.code, f.field) for f in result.findings] == [(code, field)]
    finding = result.findings[0]
    assert {k: finding.params[k] for k in params} == params
    assert finding.message == message


def test_too_many_unknown_words_message(settings: Settings) -> None:
    capped = settings.model_copy(update={"max_typo_candidates": 2})
    invoice = apply(put(note="Opmerking: qwrtzpklm bxcvnmlkj zzxqwvbnm"))
    result = run_checks(invoice, capped, None, "en")
    assert [f.code for f in result.findings] == [
        "TYPO_SUSPECTED",
        "TYPO_SUSPECTED",
        "TOO_MANY_UNKNOWN_WORDS",
    ]
    overflow = result.findings[-1]
    assert (overflow.field, overflow.params) == ("note", {"limit": 2})
    assert overflow.message == (
        "The text contains more than 2 unknown words; only the first 2 were checked for typos. "
        "Please check the rest of the text yourself."
    )


def test_text_too_long_to_check_message(settings: Settings) -> None:
    capped = settings.model_copy(update={"max_checked_words": 3})
    invoice = apply(put(note="Keuring van de drukvaten en leidingen"))
    [finding] = [f for f in run_checks(invoice, capped, None, "en").findings]
    assert (finding.code, finding.field, finding.params) == (
        "TEXT_TOO_LONG_TO_CHECK",
        "note",
        {"limit": 3, "words": 11},  # 4 in the note + 7 in the lines
    )
    assert finding.message == (
        "The text contains 11 different words; only the first 3 were checked for typos. "
        "Please check the rest of the text yourself."
    )


def test_every_code_has_a_contract_case() -> None:
    covered = {case[2] for case in CASES} | {
        "TOO_MANY_UNKNOWN_WORDS",
        "TEXT_TOO_LONG_TO_CHECK",
        "TYPO",
    }
    assert set(messages._TEMPLATES) == covered


def test_dutch_wording_for_one_case(settings: Settings) -> None:
    result = run_checks(apply(line(2, vat_rate="19"), amounts("204.06", "1180.06")), settings, None)
    assert result.findings[0].message == (
        "Regel 3: 19% is geen geldig Nederlands btw-tarief op 01-12-2026. "
        "Geldige tarieven: 21%, 9%."
    )


@pytest.mark.parametrize(
    ("day", "rate", "valid"),
    [
        ("2012-09-30", "19", True),  # last day of 19%
        ("2012-10-01", "19", False),
        ("2012-10-01", "21", True),  # first day of 21%
        ("2018-12-31", "6", True),  # last day of 6%
        ("2019-01-01", "6", False),
        ("2019-01-01", "9", True),  # first day of 9%
    ],
)
def test_rate_change_days_are_inclusive(
    day: str, rate: str, valid: bool, settings: Settings
) -> None:
    invoice = apply(put(issue_date=day), line(2, vat_rate=rate))
    flagged = {f.field for f in run_checks(invoice, settings, None).findings}
    assert ("lines[2].vat_rate" in flagged) is not valid  # other lines may be off that day


class ConfirmsTypo:
    provider, model = "stub", "stub-1"

    def complete_json(self, *_: object, **__: object) -> dict[str, Any]:
        return {
            "judgements": [
                {"id": "c0", "is_typo": True, "suggestion": "inspection", "confident": True}
            ]
        }


def test_confirmed_typo_contract(settings: Settings) -> None:
    # "ispeccion" has no dictionary correction, so guard 1 does not apply: confirmed means error.
    invoice = apply(line(1, description="Periodieke ispeccion"))
    result = run_checks(invoice, settings, ConfirmsTypo(), "en")
    [finding] = result.findings
    assert (finding.code, finding.field, finding.params) == (
        "TYPO",
        "lines[1].description",
        {"word": "ispeccion"},
    )
    assert finding.message == "Typo in line 2: 'ispeccion'. Did you mean 'inspection'?"


def test_one_keystroke_typo_is_please_check_even_when_confirmed(settings: Settings) -> None:
    invoice = apply(line(1, description="Jaarlijkse kallibratie"))
    result = run_checks(invoice, settings, ConfirmsTypo(), "en")
    [finding] = result.findings
    assert (finding.code, finding.suggestion) == ("TYPO_SUSPECTED", "kalibratie")


def test_what_was_sent_to_the_model_reaches_the_response(settings: Settings) -> None:
    """The transparency promise end to end: the response shows the exact payload."""
    invoice = apply(line(1, description="Jaarlijkse kallibratie"))
    result = run_checks(invoice, settings, ConfirmsTypo(), "en")
    assert (result.llm.status, result.llm.provider, result.llm.model) == ("used", "stub", "stub-1")
    assert result.summary == "Rejected: 1 item(s) to fix or check."
    assert result.sent_to_model is not None
    system, user = result.sent_to_model
    assert (system["role"], user["role"]) == ("system", "user")
    assert json.loads(user["content"]) == {
        "candidates": [
            {
                "id": "c0",
                "word": "kallibratie",
                "context": "Jaarlijkse kallibratie",
                "language_hint": "nl",
                "dictionary_suggestion": "kalibratie",
            }
        ]
    }


def test_no_unknown_words_means_no_model_call(settings: Settings) -> None:
    result = run_checks(apply(), settings, ConfirmsTypo(), "en")
    assert (result.llm.status, result.sent_to_model) == ("not_needed", None)


def test_dutch_formatting(settings: Settings) -> None:
    fractional = apply(
        line(1, quantity="2.5", line_total="238.00"),
        amounts("214.83", "1237.83", subtotal="1023.00"),
    )
    [finding] = run_checks(fractional, settings, None, "nl").findings
    assert finding.message == (
        "Regel 2: het regelbedrag klopt niet. 2,5 × € 95,50 = € 238,75, "
        "maar op de factuur staat € 238,00."
    )
    typo_in_note = apply(put(note="Werkzaamheiden afgerond"))
    [nl] = run_checks(typo_in_note, settings, None, "nl").findings
    [en] = run_checks(typo_in_note, settings, None, "en").findings
    assert nl.message == (
        "Mogelijke typfout in de opmerking: 'Werkzaamheiden' (bedoeld: 'Werkzaamheden'?). "
        "Controleer dit woord."
    )
    assert en.message.startswith("Possible typo in the note: 'Werkzaamheiden'")
    exempt = apply(line(1, vat_category="E"), put(vat_exemption_reason="Vrijgesteld"))
    [rate] = run_checks(exempt, settings, None, "nl").findings
    assert "btw-categorie 'vrijgesteld'" in rate.message


@pytest.mark.parametrize(
    ("query", "header", "expected"),
    [
        (None, None, "nl"),
        ("en", None, "en"),
        (None, "en-GB,en;q=0.9", "en"),
        (None, "de-DE;q=0.9, en;q=0.8", "en"),  # first supported language in the list
        ("fr", "nl", "nl"),
    ],
)
def test_language_choice(query: str | None, header: str | None, expected: str) -> None:
    assert messages.pick_language(query, header) == expected
