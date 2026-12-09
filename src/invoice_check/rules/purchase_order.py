"""PO-number check against the customer's requirement.

The pattern is configuration per customer, not a guess: large customers reject
invoices whose PO number is missing or in the wrong format.
"""

from invoice_check.models import Finding, Invoice, Severity
from invoice_check.reference_data import Customer


def check_purchase_order(invoice: Invoice, customer: Customer | None) -> list[Finding]:
    if customer is None:
        return []  # reported as CUSTOMER_UNKNOWN by the customer check

    po = invoice.purchase_order_reference
    if po is None:
        if customer.po_required:
            return [
                Finding(
                    code="PO_MISSING",
                    severity=Severity.ERROR,
                    field="purchase_order_reference",
                    params={"customer": customer.name, "example": customer.po_example},
                )
            ]
        return []

    if not customer.po_matches(po):
        return [
            Finding(
                code="PO_FORMAT_INVALID",
                severity=Severity.ERROR,
                field="purchase_order_reference",
                params={"customer": customer.name, "actual": po, "example": customer.po_example},
            )
        ]
    return []
