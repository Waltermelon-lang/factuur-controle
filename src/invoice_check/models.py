"""Canonical invoice model and check result.

Field names follow EN 16931 (the EU e-invoicing semantic model) where one exists,
with the business-term id in the description, so that UBL/CII or ERP input can be
mapped onto this model later without touching the checks (ADR-0007).
"""

from __future__ import annotations

import unicodedata
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
)

Money = Annotated[Decimal, Field(max_digits=14, decimal_places=2)]
UnitPrice = Annotated[Decimal, Field(max_digits=16, decimal_places=4)]

# Parsed at the boundary, so the rules never re-check or re-normalise input:
# "nl" becomes "NL", and a blank optional text is the same as an absent one.
CountryCode = Annotated[
    str,
    # Normalise first: Pydantic checks a pattern before its own to_upper would apply.
    BeforeValidator(lambda v: v.strip().upper() if isinstance(v, str) else v),
    StringConstraints(pattern="^[A-Z]{2}$"),
]


def _nfc(value: object) -> object:
    """One Unicode form for all text. "ü" can arrive as one character or as "u" plus a
    combining diaeresis (common from PDF extraction and macOS); the word splitter, the
    dictionaries and the standards lookup would otherwise see two different words."""
    return unicodedata.normalize("NFC", value) if isinstance(value, str) else value


def _blank_to_none(value: object) -> object:
    value = _nfc(value)
    if isinstance(value, str):
        return value.strip() or None
    return value


# Single-line fields (numbers, ids, names) end up in logs and messages: bounded, and
# without control characters, so a value cannot add a forged line to the log.
_SINGLE_LINE = r"^[^\x00-\x1f\x7f]*$"
# Free text may contain line breaks and tabs, but no other control characters.
_FREE_TEXT = r"^[^\x00-\x08\x0b\x0c\x0e-\x1f\x7f]*$"


def _visible(value: str) -> str:
    """No invisible format characters (zero-width spaces, text-direction overrides) in ids
    and names: they make a value look different from what it is, in a message to the clerk
    and in the log. In free text they are removed instead (see `_clean_text`)."""
    if any(unicodedata.category(c) == "Cf" for c in value):
        raise ValueError("contains an invisible formatting character")
    return value


Identifier = Annotated[
    str,
    BeforeValidator(_nfc),
    StringConstraints(strip_whitespace=True, min_length=1, max_length=64, pattern=_SINGLE_LINE),
    AfterValidator(_visible),
]
Name = Annotated[
    str,
    BeforeValidator(_nfc),
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200, pattern=_SINGLE_LINE),
    AfterValidator(_visible),
]
ShortOptional = Annotated[
    Annotated[str, StringConstraints(max_length=64, pattern=_SINGLE_LINE), AfterValidator(_visible)]
    | None,
    BeforeValidator(_blank_to_none),
]
OptionalText = Annotated[
    Annotated[
        str, StringConstraints(max_length=300, pattern=_SINGLE_LINE), AfterValidator(_visible)
    ]
    | None,
    BeforeValidator(_blank_to_none),
]


def _clean_text(value: object) -> object:
    """NFC, and invisible format characters removed: in free text they carry no meaning,
    but they split words unpredictably and could hide a typo from the spell check."""
    value = _nfc(value)
    if isinstance(value, str):
        return "".join(c for c in value if unicodedata.category(c) != "Cf")
    return value


def _clean_optional(value: object) -> object:
    value = _clean_text(value)
    return (value.strip() or None) if isinstance(value, str) else value


Description = Annotated[
    str,
    BeforeValidator(_clean_text),
    StringConstraints(min_length=1, max_length=1000, pattern=_FREE_TEXT),
]
Note = Annotated[
    Annotated[str, StringConstraints(max_length=2000, pattern=_FREE_TEXT)] | None,
    BeforeValidator(_clean_optional),
]


class VatCategory(StrEnum):
    """VAT category codes from EN 16931 (UNTDID 5305 subset)."""

    STANDARD = "S"  # standard or reduced rate
    ZERO = "Z"  # zero-rated
    EXEMPT = "E"  # exempt from VAT
    REVERSE_CHARGE = "AE"  # VAT reverse charge ("btw verlegd")


class Party(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name = Field(description="BT-27 / BT-44 name")
    vat_id: ShortOptional = Field(default=None, description="BT-31 / BT-48 VAT identifier")
    country: CountryCode = Field(description="ISO 3166-1 alpha-2, e.g. NL")


class InvoiceLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: Description = Field(description="BT-153 item name / description")
    quantity: Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=3)] = Field(
        description="BT-129 invoiced quantity"
    )
    unit_price: UnitPrice = Field(description="BT-146 item net price")
    line_total: Money = Field(description="BT-131 line net amount, as printed on the invoice")
    vat_category: VatCategory = Field(description="BT-151 VAT category code")
    vat_rate: Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)] = Field(
        description="BT-152 VAT rate in percent"
    )


class Invoice(BaseModel):
    """A draft invoice, as the billing system would hand it over before sending."""

    model_config = ConfigDict(extra="forbid")

    invoice_number: Identifier = Field(description="BT-1")
    issue_date: date = Field(description="BT-2")
    currency: Literal["EUR"] = Field(default="EUR", description="BT-5")
    customer_id: Identifier = Field(description="Key into the customer master data")
    seller: Party
    buyer: Party
    purchase_order_reference: ShortOptional = Field(default=None, description="BT-13 PO number")
    lines: list[InvoiceLine] = Field(min_length=1, max_length=200)
    subtotal: Money = Field(description="BT-109 total without VAT, as printed")
    vat_total: Money = Field(description="BT-110 total VAT, as printed")
    total: Money = Field(description="BT-112 total with VAT, as printed")
    vat_exemption_reason: OptionalText = Field(
        default=None, description="BT-120 e.g. 'btw verlegd' / 'reverse charge'"
    )
    note: Note = Field(default=None, description="BT-22 invoice note")

    def text_fields(self) -> list[tuple[str, str]]:
        """Free-text fields as (field path, text): what the language checks read."""
        fields = [
            (f"lines[{i}].description", line.description) for i, line in enumerate(self.lines)
        ]
        if self.note:
            fields.append(("note", self.note))
        return fields


class Severity(StrEnum):
    ERROR = "error"  # a definite error: the invoice must not be sent like this
    REVIEW = "review"  # could not be decided automatically: a person must look


class Finding(BaseModel):
    """What a rule found: a stable code plus the facts. Wording is added later (ADR-0008)."""

    code: str
    severity: Severity
    field: str
    params: dict[str, Any] = Field(default_factory=dict)
    suggestion: str | None = None


class ReportedFinding(Finding):
    """A finding with its clerk-facing message: the only kind that leaves the API."""

    message: str = Field(min_length=1)


class Verdict(StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"


class LlmInfo(BaseModel):
    status: Literal["disabled", "not_needed", "used", "unavailable"]
    provider: str | None = None
    model: str | None = None


class CheckResult(BaseModel):
    check_id: str = Field(description="Unique per check; quote it when reporting a problem.")
    verdict: Verdict
    summary: str
    findings: list[ReportedFinding]
    llm: LlmInfo
    sent_to_model: list[dict[str, str]] | None = Field(
        default=None, description="The exact payload sent to a language model, or null."
    )
    rule_set_version: str
    duration_ms: int
