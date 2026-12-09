"""Clerk-facing messages per finding code, in Dutch (default) and English (ADR-0008).

Clients integrate on the stable `code`; the wording here can change freely.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from invoice_check.models import Finding, Verdict
from invoice_check.money import format_eur

SUPPORTED = ("nl", "en")

_AMOUNT_KEYS = {"expected", "expected_per_line", "actual", "subtotal", "vat_total", "unit_price"}

_CATEGORY = {
    "nl": {"S": "standaard", "Z": "nultarief", "E": "vrijgesteld", "AE": "btw verlegd"},
    "en": {"S": "standard", "Z": "zero-rated", "E": "exempt", "AE": "reverse charge"},
}

_TEMPLATES: dict[str, dict[str, str]] = {
    "LINE_TOTAL_MISMATCH": {
        "nl": "Regel {line}: het regelbedrag klopt niet. {quantity} × {unit_price} = {expected}, "
        "maar op de factuur staat {actual}.",
        "en": "Line {line}: the line amount is wrong. {quantity} × {unit_price} = {expected}, "
        "but the invoice says {actual}.",
    },
    "SUBTOTAL_MISMATCH": {
        "nl": "Het subtotaal klopt niet: de regelbedragen tellen op tot {expected}, "
        "maar op de factuur staat {actual}.",
        "en": "The subtotal is wrong: the line amounts add up to {expected}, "
        "but the invoice says {actual}.",
    },
    "VAT_TOTAL_MISMATCH": {
        "nl": "Het btw-bedrag klopt niet: verwacht {expected}{per_line}, "
        "op de factuur staat {actual}.",
        "en": "The VAT amount is wrong: expected {expected}{per_line}, the invoice says {actual}.",
    },
    "TOTAL_MISMATCH": {
        "nl": "Het totaal klopt niet: subtotaal {subtotal} + btw {vat_total} = {expected}, "
        "maar op de factuur staat {actual}.",
        "en": "The total is wrong: subtotal {subtotal} + VAT {vat_total} = {expected}, "
        "but the invoice says {actual}.",
    },
    "VAT_RATE_INVALID": {
        "nl": "Regel {line}: {rate}% is geen geldig Nederlands btw-tarief op {date}. "
        "Geldige tarieven: {allowed}.",
        "en": "Line {line}: {rate}% is not a valid Dutch VAT rate on {date}. "
        "Valid rates: {allowed}.",
    },
    "VAT_RATE_NOT_ZERO": {
        "nl": "Regel {line}: bij btw-categorie '{category}' hoort 0% btw, maar er staat {rate}%.",
        "en": "Line {line}: VAT category '{category}' requires 0% VAT, but the line says {rate}%.",
    },
    "VAT_EXEMPTION_REASON_MISSING": {
        "nl": "De reden voor de btw-vrijstelling of -verlegging ontbreekt (bijvoorbeeld "
        "'btw verlegd'). Die vermelding is verplicht.",
        "en": "The reason for the VAT exemption or reverse charge is missing (for example "
        "'reverse charge'). It is mandatory.",
    },
    "REVERSE_CHARGE_NOT_APPLICABLE": {
        "nl": "Btw verleggen kan alleen bij een zakelijke klant in een ander EU-land. "
        "Deze klant zit in {buyer_country}.",
        "en": "Reverse charge only applies to a business customer in another EU country. "
        "This customer is in {buyer_country}.",
    },
    "BUYER_VAT_ID_MISSING": {
        "nl": "Bij btw verlegd moet het btw-nummer van de klant op de factuur staan. "
        "Dat ontbreekt.",
        "en": "With reverse charge, the customer's VAT number must be on the invoice. "
        "It is missing.",
    },
    "VAT_RULES_UNSUPPORTED": {
        "nl": "De btw-regels voor een verkoper in {country} worden nog niet automatisch "
        "gecontroleerd. Laat de btw handmatig controleren.",
        "en": "VAT rules for a seller in {country} are not checked automatically yet. "
        "Have the VAT checked manually.",
    },
    "CUSTOMER_UNKNOWN": {
        "nl": "Klant '{customer_id}' is onbekend, dus de PO-eisen kunnen niet worden "
        "gecontroleerd. Controleer het klantnummer.",
        "en": "Customer '{customer_id}' is unknown, so the PO requirements cannot be checked. "
        "Check the customer number.",
    },
    "CUSTOMER_MISMATCH": {
        "nl": "Klantnummer {customer_id} hoort bij {customer} ({customer_country}), maar op de "
        "factuur staat als koper {buyer} ({buyer_country}). Controleer het klantnummer en de "
        "koper.",
        "en": "Customer number {customer_id} belongs to {customer} ({customer_country}), but the "
        "buyer on the invoice is {buyer} ({buyer_country}). Check the customer number and the "
        "buyer.",
    },
    "PO_MISSING": {
        "nl": "{customer} eist een PO-nummer op de factuur, maar dat ontbreekt. "
        "Voorbeeld van het juiste formaat: {example}.",
        "en": "{customer} requires a PO number on the invoice, but it is missing. "
        "Example of the required format: {example}.",
    },
    "PO_FORMAT_INVALID": {
        "nl": "Het PO-nummer '{actual}' heeft niet het formaat dat {customer} eist. "
        "Voorbeeld van het juiste formaat: {example}.",
        "en": "PO number '{actual}' is not in the format {customer} requires. "
        "Example of the required format: {example}.",
    },
    "STANDARD_WITHDRAWN": {
        "nl": "In {location} staat {cited}. ISO heeft {reference} ingetrokken{replacement}. "
        "Controleer of de oude versie bewust is genoemd, bijvoorbeeld in een overgangsperiode.",
        "en": "{location_cap} cites {cited}. ISO has withdrawn {reference}{replacement}. "
        "Check whether the old version is intended, for example during a transition period.",
    },
    "VAT_RATES_UNKNOWN_FOR_DATE": {
        "nl": "Voor de factuurdatum {date} zijn geen btw-tarieven bekend. "
        "Laat de btw handmatig controleren.",
        "en": "No VAT rates are known for the invoice date {date}. Have the VAT checked manually.",
    },
    "TOO_MANY_UNKNOWN_WORDS": {
        "nl": "De tekst bevat meer dan {limit} onbekende woorden; alleen de eerste {limit} zijn "
        "op typfouten gecontroleerd. Controleer de rest van de tekst zelf.",
        "en": "The text contains more than {limit} unknown words; only the first {limit} were "
        "checked for typos. Please check the rest of the text yourself.",
    },
    "TEXT_TOO_LONG_TO_CHECK": {
        "nl": "De tekst bevat {words} verschillende woorden; alleen de eerste {limit} zijn op "
        "typfouten gecontroleerd. Controleer de rest van de tekst zelf.",
        "en": "The text contains {words} different words; only the first {limit} were checked "
        "for typos. Please check the rest of the text yourself.",
    },
    "TYPO": {
        "nl": "Typfout in {location}: '{word}'. Bedoeld: '{suggestion}'?",
        "en": "Typo in {location}: '{word}'. Did you mean '{suggestion}'?",
    },
    "TYPO_SUSPECTED": {
        "nl": "Mogelijke typfout in {location}: '{word}'{hint}. Controleer dit woord.",
        "en": "Possible typo in {location}: '{word}'{hint}. Please check this word.",
    },
}

_SUMMARY = {
    "nl": {
        Verdict.APPROVED: "Goedgekeurd: geen fouten gevonden.",
        Verdict.REJECTED: "Afgewezen: {n} punt(en) om aan te passen of te controleren.",
    },
    "en": {
        Verdict.APPROVED: "Approved: no errors found.",
        Verdict.REJECTED: "Rejected: {n} item(s) to fix or check.",
    },
}


def pick_language(query_lang: str | None, accept_language: str | None) -> str:
    for candidate in (query_lang, *(accept_language or "").split(",")):
        code = (candidate or "").strip().split(";")[0].split("-")[0].lower()
        if code in SUPPORTED:
            return code
    return "nl"


def _location(field: str, lang: str) -> str:
    if field.startswith("lines["):
        number = int(field[6 : field.index("]")]) + 1
        return f"regel {number}" if lang == "nl" else f"line {number}"
    if field == "note":
        return "de opmerking" if lang == "nl" else "the note"
    return field


def _format(key: str, value: Any, lang: str) -> str:
    if isinstance(value, Decimal):
        if key in _AMOUNT_KEYS:
            return format_eur(value, lang)
        text = format(value.normalize(), "f")
        return text.replace(".", ",") if lang == "nl" else text
    if isinstance(value, date):
        return value.strftime("%d-%m-%Y") if lang == "nl" else value.isoformat()
    if isinstance(value, list):
        return ", ".join(f"{_format('rate', v, lang)}%" for v in value)
    return str(value)


def render(finding: Finding, lang: str) -> str:
    params = {k: _format(k, v, lang) for k, v in finding.params.items()}
    if "category" in finding.params:
        params["category"] = _CATEGORY[lang].get(finding.params["category"], params["category"])
    location = _location(finding.field, lang)
    params["location"], params["location_cap"] = location, location[:1].upper() + location[1:]
    if finding.code == "VAT_TOTAL_MISMATCH":
        alt = params.get("expected_per_line")
        params["per_line"] = (
            ""
            if alt is None
            else f" (afgerond over het totaal), of {alt} (afgerond per regel)"
            if lang == "nl"
            else f" (rounded over the total), or {alt} (rounded per line)"
        )
    if finding.code == "STANDARD_WITHDRAWN":
        current = finding.params.get("replaced_by")
        word = "vervangen door" if lang == "nl" else "replaced by"
        params["replacement"] = f" ({word} {current})" if current else ""
    if finding.code.startswith("TYPO"):
        params["suggestion"] = finding.suggestion or "?"
        if finding.suggestion:
            params["hint"] = (
                f" (bedoeld: '{finding.suggestion}'?)"
                if lang == "nl"
                else f" (did you mean '{finding.suggestion}'?)"
            )
        else:
            params["hint"] = ""
    params.setdefault("example", "—")
    return _TEMPLATES[finding.code][lang].format(**params)


def summary(verdict: Verdict, count: int, lang: str) -> str:
    return _SUMMARY[lang][verdict].format(n=count)
