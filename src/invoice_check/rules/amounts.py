"""Amount checks: line totals, subtotal, VAT total and grand total.

Each check compares against the amounts *as printed* on the invoice, not against
our own recomputed upstream values. One wrong line total therefore produces one
finding, instead of cascading into subtotal, VAT and total findings as well.

VAT may be rounded per line or over the total, as long as a business sticks to one
method (Belastingdienst, "Btw-bedrag afronden"). Both are accepted, so a correctly
rounded invoice is never rejected.
"""

from collections import defaultdict
from decimal import Decimal

from invoice_check.models import Finding, Invoice, Severity, VatCategory
from invoice_check.money import round_cents


def check_amounts(invoice: Invoice) -> list[Finding]:
    findings: list[Finding] = []

    for i, line in enumerate(invoice.lines):
        expected = round_cents(line.quantity * line.unit_price)
        if line.line_total != expected:
            findings.append(
                Finding(
                    code="LINE_TOTAL_MISMATCH",
                    severity=Severity.ERROR,
                    field=f"lines[{i}].line_total",
                    params={
                        "line": i + 1,
                        "quantity": line.quantity,
                        "unit_price": line.unit_price,
                        "expected": expected,
                        "actual": line.line_total,
                    },
                )
            )

    expected_subtotal = sum((line.line_total for line in invoice.lines), Decimal("0"))
    if invoice.subtotal != expected_subtotal:
        findings.append(
            Finding(
                code="SUBTOTAL_MISMATCH",
                severity=Severity.ERROR,
                field="subtotal",
                params={"expected": expected_subtotal, "actual": invoice.subtotal},
            )
        )

    over_total, per_line = expected_vat_total(invoice), vat_rounded_per_line(invoice)
    if invoice.vat_total not in (over_total, per_line):
        params: dict[str, object] = {"expected": over_total, "actual": invoice.vat_total}
        if per_line != over_total:
            params["expected_per_line"] = per_line
        findings.append(
            Finding(
                code="VAT_TOTAL_MISMATCH",
                severity=Severity.ERROR,
                field="vat_total",
                params=params,
            )
        )

    expected_total = invoice.subtotal + invoice.vat_total
    if invoice.total != expected_total:
        findings.append(
            Finding(
                code="TOTAL_MISMATCH",
                severity=Severity.ERROR,
                field="total",
                params={
                    "expected": expected_total,
                    "actual": invoice.total,
                    "subtotal": invoice.subtotal,
                    "vat_total": invoice.vat_total,
                },
            )
        )

    return findings


def expected_vat_total(invoice: Invoice) -> Decimal:
    """VAT rounded over the total: per (category, rate) group, as in the EN 16931 breakdown."""
    groups: dict[tuple[VatCategory, Decimal], Decimal] = defaultdict(Decimal)
    for line in invoice.lines:
        groups[(line.vat_category, line.vat_rate)] += line.line_total
    return sum(
        (round_cents(net * rate / 100) for (_, rate), net in groups.items()),
        Decimal("0.00"),
    )


def vat_rounded_per_line(invoice: Invoice) -> Decimal:
    """VAT rounded per invoice line, the other method Dutch rules allow."""
    return sum(
        (round_cents(line.line_total * line.vat_rate / 100) for line in invoice.lines),
        Decimal("0.00"),
    )


def recalculate(invoice: Invoice) -> Invoice:
    """The invoice with correct line totals, subtotal, VAT (rounded over the total) and total.

    Serves the demo form's "recalculate" button, so the amount rules exist only here.
    """
    lines = [
        line.model_copy(update={"line_total": round_cents(line.quantity * line.unit_price)})
        for line in invoice.lines
    ]
    draft = invoice.model_copy(update={"lines": lines})
    subtotal = sum((line.line_total for line in lines), Decimal("0.00"))
    vat = expected_vat_total(draft)
    return draft.model_copy(
        update={"subtotal": subtotal, "vat_total": vat, "total": subtotal + vat}
    )
