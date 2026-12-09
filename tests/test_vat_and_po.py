from datetime import date

import pytest

from invoice_check.config import Settings
from invoice_check.reference_data import load_customers, load_vat_rates, standard_rates_on
from invoice_check.rules.purchase_order import check_purchase_order
from invoice_check.rules.vat import check_vat
from tests.conftest import D, line, make_invoice

DE_BUYER = {"name": "Rheinwerk Anlagenbau GmbH", "vat_id": "DE123456789", "country": "DE"}


def vat_codes(settings: Settings, **overrides: object) -> list[str]:
    invoice = make_invoice(**overrides)
    return [f.code for f in check_vat(invoice, load_vat_rates(settings.data_dir))]


def test_dutch_rates_depend_on_the_invoice_date(settings: Settings) -> None:
    rates = load_vat_rates(settings.data_dir)
    assert standard_rates_on(rates, "NL", date(2026, 12, 1)) == {D("21"), D("9")}
    assert standard_rates_on(rates, "NL", date(2018, 6, 1)) == {D("21"), D("6")}


def test_old_rate_is_rejected(settings: Settings) -> None:
    lines = [line("1", "100.00", "100.00", rate="19")]
    assert vat_codes(settings, lines=lines) == ["VAT_RATE_INVALID"]


def test_exempt_without_reason_is_rejected(settings: Settings) -> None:
    lines = [line("1", "100.00", "100.00", category="E", rate="0")]
    assert vat_codes(settings, lines=lines) == ["VAT_EXEMPTION_REASON_MISSING"]
    assert vat_codes(settings, lines=lines, vat_exemption_reason="Vrijgesteld (art. 11)") == []


def test_zero_category_must_have_zero_rate(settings: Settings) -> None:
    lines = [line("1", "100.00", "100.00", category="AE", rate="21")]
    codes = vat_codes(settings, lines=lines, buyer=DE_BUYER, vat_exemption_reason="btw verlegd")
    assert codes == ["VAT_RATE_NOT_ZERO"]


def test_reverse_charge_to_eu_business_is_fine(settings: Settings) -> None:
    lines = [line("1", "100.00", "100.00", category="AE", rate="0")]
    assert (
        vat_codes(settings, lines=lines, buyer=DE_BUYER, vat_exemption_reason="btw verlegd") == []
    )


@pytest.mark.parametrize(
    ("buyer", "expected"),
    [
        ({"name": "X", "vat_id": "NL1", "country": "NL"}, ["REVERSE_CHARGE_NOT_APPLICABLE"]),
        ({"name": "X", "vat_id": "CH1", "country": "CH"}, ["REVERSE_CHARGE_NOT_APPLICABLE"]),
        ({"name": "X", "vat_id": None, "country": "DE"}, ["BUYER_VAT_ID_MISSING"]),
    ],
)
def test_reverse_charge_misuse(settings: Settings, buyer: dict, expected: list[str]) -> None:
    lines = [line("1", "100.00", "100.00", category="AE", rate="0")]
    assert (
        vat_codes(settings, lines=lines, buyer=buyer, vat_exemption_reason="btw verlegd")
        == expected
    )


def test_german_seller_goes_to_review_not_approval(settings: Settings) -> None:
    seller = {"name": "Keurvast GmbH", "vat_id": "DE999", "country": "DE"}
    assert vat_codes(settings, seller=seller) == ["VAT_RULES_UNSUPPORTED"]


@pytest.mark.parametrize(
    ("customer_id", "po", "expected"),
    [
        ("C-1001", "PO-2026-00042", []),
        ("C-1001", " PO-2026-00042 ", []),
        ("C-1001", None, ["PO_MISSING"]),
        ("C-1001", "PO-2026-42", ["PO_FORMAT_INVALID"]),
        ("C-1002", "4500123456", []),
        ("C-1002", "450012345", ["PO_FORMAT_INVALID"]),
        ("C-1003", None, []),
        ("C-1003", "anything", []),
        ("C-9999", "PO-2026-00042", []),  # unknown customer: see the customer check
    ],
)
def test_purchase_order(
    settings: Settings, customer_id: str, po: str | None, expected: list[str]
) -> None:
    invoice = make_invoice(customer_id=customer_id, purchase_order_reference=po)
    customer = load_customers(settings.data_dir).get(customer_id)
    assert [f.code for f in check_purchase_order(invoice, customer)] == expected
