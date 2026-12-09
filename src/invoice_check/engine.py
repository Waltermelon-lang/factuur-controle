"""Run every check on an invoice and decide the verdict.

The verdict is deterministic: any finding, whether a definite error or something a
person must review, means the invoice is not sent as is (fail closed, ADR-0001).
Each check is a function of the invoice and reference data; this module only loads
that data, runs the checks in order, adds the clerk's wording and logs the outcome.
"""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from invoice_check import messages
from invoice_check.config import Settings
from invoice_check.llm import LanguageModel
from invoice_check.models import CheckResult, Invoice, ReportedFinding, Verdict
from invoice_check.reference_data import Customer, VatRate, load_customers, load_vat_rates
from invoice_check.rules.amounts import check_amounts
from invoice_check.rules.customer import check_customer
from invoice_check.rules.purchase_order import check_purchase_order
from invoice_check.rules.standards import WithdrawnStandards, check_standards, load_withdrawn
from invoice_check.rules.vat import check_vat
from invoice_check.spelling.check import check_spelling
from invoice_check.spelling.dictionary import load_glossary, warm_up

RULE_SET_VERSION = "2026-12-08"

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ReferenceData:
    customers: dict[str, Customer]
    vat_rates: dict[str, list[VatRate]]
    withdrawn_standards: WithdrawnStandards
    glossary: frozenset[str]


@cache
def load_reference_data(data_dir: Path) -> ReferenceData:
    """Everything the checks read. Called at startup, so bad data stops the service there."""
    return ReferenceData(
        customers=load_customers(data_dir),
        vat_rates=load_vat_rates(data_dir),
        withdrawn_standards=load_withdrawn(data_dir),
        glossary=load_glossary(data_dir / "glossary"),
    )


def prepare(settings: Settings) -> None:
    """Load and validate all reference data and the dictionaries before the first request."""
    load_reference_data(settings.data_dir)
    warm_up()


def run_checks(
    invoice: Invoice, settings: Settings, model: LanguageModel | None, lang: str = "nl"
) -> CheckResult:
    started = time.perf_counter()
    ref = load_reference_data(settings.data_dir)
    names = [invoice.seller.name, invoice.buyer.name, *(c.name for c in ref.customers.values())]
    customer = ref.customers.get(invoice.customer_id)

    spelling, llm_info, sent = check_spelling(
        invoice,
        ref.glossary,
        names,
        model,
        settings.max_typo_candidates,
        settings.max_checked_words,
    )
    findings = [
        *check_amounts(invoice),
        *check_vat(invoice, ref.vat_rates),
        *check_customer(invoice, customer),
        *check_purchase_order(invoice, customer),
        *check_standards(invoice, ref.withdrawn_standards),
        *spelling,
    ]
    reported = [ReportedFinding(**dict(f), message=messages.render(f, lang)) for f in findings]
    verdict = Verdict.REJECTED if reported else Verdict.APPROVED
    result = CheckResult(
        check_id=str(uuid.uuid4()),
        verdict=verdict,
        summary=messages.summary(verdict, len(reported), lang),
        findings=reported,
        llm=llm_info,
        sent_to_model=sent,
        rule_set_version=RULE_SET_VERSION,
        duration_ms=round((time.perf_counter() - started) * 1000),
    )
    # One line per check, for operations. Codes and ids only, never invoice text.
    log.info(
        "check_id=%s invoice=%s verdict=%s codes=%s llm=%s duration_ms=%d",
        result.check_id,
        invoice.invoice_number,
        verdict.value,
        ",".join(f.code for f in reported) or "-",
        llm_info.status,
        result.duration_ms,
    )
    return result
