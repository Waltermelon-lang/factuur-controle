"""Is the buyer on the invoice the customer the master data says it is?

The customer id decides which PO rule applies; the buyer's country and VAT number decide
the VAT treatment. If the id and the buyer disagree, one of them is wrong, and either the
PO rule or the VAT rules are applied to the wrong party. So they must match.

A mismatch is "please check", not an error: names legitimately vary ("Gem. Waterveld"),
but the invoice never passes without a person looking.
"""

from __future__ import annotations

import re

from invoice_check.models import Finding, Invoice, Severity
from invoice_check.reference_data import Customer


def _same_name(a: str, b: str) -> bool:
    """Case and spacing do not matter; anything else does."""
    return re.sub(r"\s+", " ", a).strip().casefold() == re.sub(r"\s+", " ", b).strip().casefold()


def check_customer(invoice: Invoice, customer: Customer | None) -> list[Finding]:
    if customer is None:
        # Fail closed: without master data no PO requirement can be checked.
        return [
            Finding(
                code="CUSTOMER_UNKNOWN",
                severity=Severity.ERROR,
                field="customer_id",
                params={"customer_id": invoice.customer_id},
            )
        ]
    buyer = invoice.buyer
    if _same_name(buyer.name, customer.name) and buyer.country == customer.country:
        return []
    return [
        Finding(
            code="CUSTOMER_MISMATCH",
            severity=Severity.REVIEW,
            field="buyer",
            params={
                "customer_id": customer.id,
                "customer": customer.name,
                "customer_country": customer.country,
                "buyer": buyer.name,
                "buyer_country": buyer.country,
            },
        )
    ]
