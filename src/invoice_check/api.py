"""HTTP API. The OpenAPI contract at /docs is the integration agreement (ADR-0002)."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version
from typing import Annotated, Any

from fastapi import Body, Depends, FastAPI, Header, Query, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel

from invoice_check.config import DATA_DIR, Settings, get_settings
from invoice_check.engine import RULE_SET_VERSION, load_reference_data, prepare, run_checks
from invoice_check.llm import LanguageModel, OpenAICompatibleModel
from invoice_check.messages import pick_language
from invoice_check.models import CheckResult, Invoice
from invoice_check.reference_data import Customer
from invoice_check.rules.amounts import recalculate


class Utf8JSONResponse(JSONResponse):
    """JSON with an explicit charset.

    Without it, Windows PowerShell 5.1 (Invoke-RestMethod) decodes the body as Latin-1
    and a clerk message reads "â¬1,880.00" instead of "€1,880.00".
    """

    media_type = "application/json; charset=utf-8"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Fail fast: invalid reference data stops the service at startup, not at request one."""
    if not logging.getLogger().handlers:
        logging.basicConfig(
            level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
        )
    prepare(get_settings())
    yield


app = FastAPI(
    title="Invoice check",
    lifespan=lifespan,
    default_response_class=Utf8JSONResponse,
    version=version("invoice-check"),
    description="Checks a draft invoice (amounts, VAT, PO number, typos) before it is sent.",
)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """FastAPI's own 422 response, with the same charset (it echoes the invoice text)."""
    response = await request_validation_exception_handler(request, exc)
    response.headers["content-type"] = Utf8JSONResponse.media_type
    return response


def get_model(settings: Annotated[Settings, Depends(get_settings)]) -> LanguageModel | None:
    return OpenAICompatibleModel(settings) if settings.llm_enabled else None


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    """A person opening the address by hand lands on the interactive page, not a 404."""
    return RedirectResponse("/docs")


@app.get("/api/health")
def health(settings: Annotated[Settings, Depends(get_settings)]) -> dict[str, object]:
    return {
        "status": "ok",
        "rule_set_version": RULE_SET_VERSION,
        "llm_enabled": settings.llm_enabled,
        "llm_provider": settings.llm_provider if settings.llm_enabled else None,
    }


@app.get("/api/v1/customers")
def customers(settings: Annotated[Settings, Depends(get_settings)]) -> list[Customer]:
    return list(load_reference_data(settings.data_dir).customers.values())


class Example(BaseModel):
    id: str
    invoice: Invoice


@app.get("/api/v1/examples")
def examples(settings: Annotated[Settings, Depends(get_settings)]) -> list[Example]:
    """The fictional example invoices from the README, for the demo form."""
    return [
        Example(id=path.stem, invoice=Invoice.model_validate_json(path.read_text(encoding="utf-8")))
        for path in sorted((settings.data_dir / "examples").glob("*.json"))
    ]


@app.post("/api/v1/invoices/recalculate")
def recalculate_amounts(invoice: Invoice) -> Invoice:
    """The invoice with correct line totals, subtotal, VAT and total.

    For the demo form's "recalculate" button: the amount rules live only in the API.
    """
    return recalculate(invoice)


_EXAMPLE_SUMMARIES = {
    "01-approved-municipality": "Approved: all in order",
    "02-rejected-missing-po-wrong-total": "Rejected: missing PO number, wrong total",
    "03-rejected-po-format-and-typos": "Rejected: PO format, withdrawn standard, typos",
    "04-approved-reverse-charge-germany": "Approved: reverse charge to a German customer",
    "05-rejected-old-vat-rate-with-injection": "Rejected: old VAT rate, injection attempt in text",
}


def _example_bodies() -> dict[str, Any]:
    """The example invoices as the 'Try it out' dropdown on /docs shows them.

    A missing summary raises at start-up, so a new example cannot appear undocumented.
    """
    return {
        path.stem: {
            "summary": _EXAMPLE_SUMMARIES[path.stem],
            "value": json.loads(path.read_text(encoding="utf-8")),
        }
        for path in sorted((DATA_DIR / "examples").glob("*.json"))
    }


_EXAMPLE_BODIES = _example_bodies()


@app.post("/api/v1/checks")
def check_invoice(
    invoice: Annotated[Invoice, Body(openapi_examples=_EXAMPLE_BODIES)],
    settings: Annotated[Settings, Depends(get_settings)],
    model: Annotated[LanguageModel | None, Depends(get_model)],
    lang: Annotated[str | None, Query(description="nl (default) or en")] = None,
    accept_language: Annotated[str | None, Header()] = None,
    ai: Annotated[
        bool,
        Query(
            description="false skips the AI step for this check. It can never switch on a "
            "model the server does not have configured (ADR-0004)."
        ),
    ] = True,
) -> CheckResult:
    # `model` is None unless the server is configured, so `ai=true` only means "use it if present".
    return run_checks(
        invoice, settings, model if ai else None, pick_language(lang, accept_language)
    )
