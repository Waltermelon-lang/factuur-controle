"""Customer master data and VAT rate table, loaded from YAML in data/.

In production the customer rules come from the ERP/CRM (ADR-0005); the checks
only depend on the `Customer` shape, not on where it is stored.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, PrivateAttr, TypeAdapter, model_validator


class Customer(BaseModel):
    id: str
    name: str
    country: str
    po_required: bool = False
    po_pattern: str | None = None
    po_example: str | None = None

    _po_regex: re.Pattern[str] | None = PrivateAttr(default=None)

    @model_validator(mode="after")
    def _parse_po_rule(self) -> Customer:
        """Compile the pattern once, and refuse a customer whose own example breaks it.

        ASCII mode: without it a digit class also accepts full-width and Arabic-Indic
        digits (U+FF10 to U+FF19, U+0660 to U+0669), which the customer's ERP would reject.
        A clerk is shown `po_example` as the right format, so it must match the rule.
        """
        if self.po_pattern is not None:
            self._po_regex = re.compile(self.po_pattern, re.ASCII)
            if self.po_example is not None and not self.po_matches(self.po_example):
                raise ValueError(f"po_example {self.po_example!r} does not match po_pattern")
        return self

    def po_matches(self, po: str) -> bool:
        """The whole PO number matches the customer's pattern (or there is no pattern)."""
        return self._po_regex is None or self._po_regex.fullmatch(po) is not None


class VatRate(BaseModel):
    rate: Decimal
    valid_from: date
    valid_to: date | None = None

    def valid_on(self, day: date) -> bool:
        return self.valid_from <= day and (self.valid_to is None or day <= self.valid_to)


def _load_yaml(path: Path) -> object:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


@lru_cache
def load_customers(data_dir: Path) -> dict[str, Customer]:
    customers = TypeAdapter(list[Customer]).validate_python(_load_yaml(data_dir / "customers.yaml"))
    return {c.id: c for c in customers}


@lru_cache
def load_vat_rates(data_dir: Path) -> dict[str, list[VatRate]]:
    return TypeAdapter(dict[str, list[VatRate]]).validate_python(
        _load_yaml(data_dir / "vat_rates.yaml")
    )


def standard_rates_on(rates: dict[str, list[VatRate]], country: str, day: date) -> set[Decimal]:
    return {r.rate for r in rates.get(country, []) if r.valid_on(day)}
