"""VAT rule checks for a Dutch seller (core scope, ADR-0001).

Covers: the rate is a valid Dutch rate on the invoice date; zero-rated, exempt and
reverse-charge lines carry 0 %; exempt and reverse charge state a reason; reverse
charge is only used for an EU business customer in another country with a VAT ID.
German domestic VAT is on the roadmap; a German seller is flagged for review
instead of being approved unchecked (fail closed).
"""

from decimal import Decimal

from invoice_check.models import Finding, Invoice, Severity, VatCategory
from invoice_check.reference_data import VatRate, standard_rates_on

EU_COUNTRIES = frozenset(
    [
        "AT",
        "BE",
        "BG",
        "CY",
        "CZ",
        "DE",
        "DK",
        "EE",
        "ES",
        "FI",
        "FR",
        "GR",
        "HR",
        "HU",
        "IE",
        "IT",
        "LT",
        "LU",
        "LV",
        "MT",
        "NL",
        "PL",
        "PT",
        "RO",
        "SE",
        "SI",
        "SK",
    ]
)
SUPPORTED_SELLER_COUNTRIES = frozenset({"NL"})


def check_vat(invoice: Invoice, vat_rates: dict[str, list[VatRate]]) -> list[Finding]:
    seller_country = invoice.seller.country
    if seller_country not in SUPPORTED_SELLER_COUNTRIES:
        return [
            Finding(
                code="VAT_RULES_UNSUPPORTED",
                severity=Severity.REVIEW,
                field="seller.country",
                params={"country": seller_country},
            )
        ]

    findings: list[Finding] = []
    valid_rates = standard_rates_on(vat_rates, seller_country, invoice.issue_date)
    if not valid_rates:
        return [
            Finding(
                code="VAT_RATES_UNKNOWN_FOR_DATE",
                severity=Severity.REVIEW,
                field="issue_date",
                params={"date": invoice.issue_date},
            )
        ]
    categories = {line.vat_category for line in invoice.lines}

    for i, line in enumerate(invoice.lines):
        field = f"lines[{i}].vat_rate"
        if line.vat_category == VatCategory.STANDARD and line.vat_rate not in valid_rates:
            findings.append(
                Finding(
                    code="VAT_RATE_INVALID",
                    severity=Severity.ERROR,
                    field=field,
                    params={
                        "line": i + 1,
                        "rate": line.vat_rate,
                        "allowed": sorted(valid_rates, reverse=True),
                        "date": invoice.issue_date,
                    },
                )
            )
        elif line.vat_category != VatCategory.STANDARD and line.vat_rate != Decimal("0"):
            findings.append(
                Finding(
                    code="VAT_RATE_NOT_ZERO",
                    severity=Severity.ERROR,
                    field=field,
                    params={
                        "line": i + 1,
                        "category": line.vat_category.value,
                        "rate": line.vat_rate,
                    },
                )
            )

    needs_reason = categories & {VatCategory.EXEMPT, VatCategory.REVERSE_CHARGE}
    if needs_reason and not invoice.vat_exemption_reason:
        findings.append(
            Finding(
                code="VAT_EXEMPTION_REASON_MISSING",
                severity=Severity.ERROR,
                field="vat_exemption_reason",
                params={"category": sorted(c.value for c in needs_reason)[0]},
            )
        )

    if VatCategory.REVERSE_CHARGE in categories:
        buyer_country = invoice.buyer.country
        if buyer_country == seller_country or buyer_country not in EU_COUNTRIES:
            findings.append(
                Finding(
                    code="REVERSE_CHARGE_NOT_APPLICABLE",
                    severity=Severity.ERROR,
                    field="buyer.country",
                    params={"buyer_country": buyer_country, "seller_country": seller_country},
                )
            )
        if not invoice.buyer.vat_id:
            findings.append(
                Finding(
                    code="BUYER_VAT_ID_MISSING",
                    severity=Severity.ERROR,
                    field="buyer.vat_id",
                )
            )

    return findings
