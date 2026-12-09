from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from invoice_check import messages
from invoice_check.models import Invoice
from invoice_check.money import format_eur, round_cents
from invoice_check.rules.amounts import check_amounts, expected_vat_total, recalculate
from tests.conftest import D, line, make_invoice


def codes(invoice: Invoice) -> list[str]:
    return [f.code for f in check_amounts(invoice)]


def test_round_cents_is_half_up_not_bankers() -> None:
    assert round_cents(D("0.125")) == D("0.13")
    assert round_cents(D("0.135")) == D("0.14")
    assert round_cents(D("2.675")) == D("2.68")  # float would give 2.67


def test_format_eur() -> None:
    assert format_eur(D("1210"), "nl") == "€ 1.210,00"
    assert format_eur(D("1210"), "en") == "€1,210.00"


def test_valid_invoice_has_no_amount_findings() -> None:
    assert codes(make_invoice()) == []


def test_wrong_line_total_is_reported_once_without_cascading() -> None:
    invoice = make_invoice(
        lines=[line("4", "185.00", "750.00"), line("1", "45.00", "45.00")],
        subtotal="795.00",
        vat_total="166.95",
        total="961.95",
    )
    findings = check_amounts(invoice)
    assert [f.code for f in findings] == ["LINE_TOTAL_MISMATCH"]
    assert findings[0].field == "lines[0].line_total"
    assert findings[0].params["expected"] == D("740.00")


def test_subtotal_vat_and_total_are_checked_independently() -> None:
    assert codes(make_invoice(subtotal="977.00", total="1181.96")) == ["SUBTOTAL_MISMATCH"]
    assert codes(make_invoice(vat_total="205.00", total="1181.00")) == ["VAT_TOTAL_MISMATCH"]
    assert codes(make_invoice(total="1189.96")) == ["TOTAL_MISMATCH"]


def test_vat_is_rounded_per_rate_group() -> None:
    invoice = make_invoice(
        lines=[line("1", "10.05", "10.05", rate="21"), line("1", "10.05", "10.05", rate="9")],
        subtotal="20.10",
        vat_total="3.01",  # 2.1105 -> 2.11 and 0.9045 -> 0.90
        total="23.11",
    )
    assert expected_vat_total(invoice) == D("3.01")
    assert codes(invoice) == []


def test_reverse_charge_lines_add_no_vat() -> None:
    invoice = make_invoice(
        lines=[line("2", "780.00", "1560.00", category="AE", rate="0")],
        subtotal="1560.00",
        vat_total="0.00",
        total="1560.00",
    )
    assert codes(invoice) == []


prices = st.decimals(min_value=Decimal("0.01"), max_value=Decimal("9999.99"), places=2)
quantities = st.integers(min_value=1, max_value=500)
rates = st.sampled_from(["21", "9"])


@given(st.lists(st.tuples(quantities, prices, rates), min_size=1, max_size=12))
def test_property_consistent_invoice_passes_and_one_cent_off_fails(
    rows: list[tuple[int, Decimal, str]],
) -> None:
    lines = [line(str(q), str(p), str(round_cents(q * p)), rate=r) for q, p, r in rows]
    draft = make_invoice(lines=lines, subtotal="0", vat_total="0", total="0")
    subtotal = sum((round_cents(q * p) for q, p, _ in rows), Decimal("0"))
    vat = expected_vat_total(draft)
    good = make_invoice(
        lines=lines, subtotal=str(subtotal), vat_total=str(vat), total=str(subtotal + vat)
    )
    assert codes(good) == []

    off_by_a_cent = make_invoice(
        lines=lines,
        subtotal=str(subtotal),
        vat_total=str(vat),
        total=str(subtotal + vat + D("0.01")),
    )
    assert codes(off_by_a_cent) == ["TOTAL_MISMATCH"]


def test_vat_rounded_per_line_or_over_the_total_are_both_legal() -> None:
    # 3 x €0.12 at 21%: per line 3 x 0.03 = 0.09; over the total 0.36 x 21% = 0.0756 -> 0.08.
    lines = [line("1", "0.12", "0.12") for _ in range(3)]
    for vat, total in (("0.09", "0.45"), ("0.08", "0.44")):
        invoice = make_invoice(lines=lines, subtotal="0.36", vat_total=vat, total=total)
        assert codes(invoice) == [], vat

    wrong = make_invoice(lines=lines, subtotal="0.36", vat_total="0.10", total="0.46")
    [finding] = check_amounts(wrong)
    assert finding.params == {
        "expected": D("0.08"),
        "expected_per_line": D("0.09"),
        "actual": D("0.10"),
    }
    assert messages.render(finding, "nl") == (
        "Het btw-bedrag klopt niet: verwacht € 0,08 (afgerond over het totaal), "
        "of € 0,09 (afgerond per regel), op de factuur staat € 0,10."
    )


def test_recalculate_fixes_every_amount() -> None:
    broken = make_invoice(
        lines=[line("3", "0.07", "9.99", rate="21"), line("1", "0.07", "0.00", rate="21.00")],
        subtotal="0",
        vat_total="0",
        total="0",
    )
    fixed = recalculate(broken)
    assert [x.line_total for x in fixed.lines] == [D("0.21"), D("0.07")]
    assert (fixed.subtotal, fixed.vat_total, fixed.total) == (D("0.28"), D("0.06"), D("0.34"))
    assert codes(fixed) == []


signed_prices = st.decimals(min_value=Decimal("-999.99"), max_value=Decimal("9999.99"), places=3)


@given(
    st.lists(
        st.tuples(quantities, signed_prices, st.sampled_from(["21", "21.00", "9"])),
        min_size=1,
        max_size=12,
    )
)
def test_property_recalculated_invoice_always_passes(rows: list[tuple[int, Decimal, str]]) -> None:
    lines = [line(str(q), str(p), "0", rate=r) for q, p, r in rows]
    assert (
        codes(recalculate(make_invoice(lines=lines, subtotal="0", vat_total="0", total="0"))) == []
    )
