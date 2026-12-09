from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from invoice_check.config import DATA_DIR, Settings
from invoice_check.models import Invoice

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = DATA_DIR / "examples"


@pytest.fixture
def settings() -> Settings:
    return Settings(llm_enabled=False, data_dir=DATA_DIR)


def load_example(name: str) -> Invoice:
    return Invoice.model_validate_json((EXAMPLES / f"{name}.json").read_text(encoding="utf-8"))


def make_invoice(**overrides: Any) -> Invoice:
    """A valid, approvable invoice; override any field to break exactly one thing."""
    data: dict[str, Any] = json.loads(
        (EXAMPLES / "01-approved-municipality.json").read_text(encoding="utf-8")
    )
    data.update(overrides)
    return Invoice.model_validate(data)


def line(
    qty: str, price: str, total: str, category: str = "S", rate: str = "21", text: str = "Keuring"
) -> dict[str, Any]:
    return {
        "description": text,
        "quantity": qty,
        "unit_price": price,
        "line_total": total,
        "vat_category": category,
        "vat_rate": rate,
    }


D = Decimal
