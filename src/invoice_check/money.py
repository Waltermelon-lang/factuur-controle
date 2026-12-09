"""Money arithmetic and formatting.

All amounts are Decimal and rounded half-up to the cent, the way invoices are
printed. Never use float for money: 0.1 + 0.2 != 0.3.
"""

from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def round_cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def format_eur(value: Decimal, lang: str = "nl") -> str:
    """€ 1.210,00 (nl) or €1,210.00 (en)."""
    text = f"{round_cents(value):,.2f}"
    if lang == "nl":
        text = text.replace(",", "_").replace(".", ",").replace("_", ".")
        return f"€ {text}"
    return f"€{text}"
