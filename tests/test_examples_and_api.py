"""Golden tests over the README examples, and end-to-end tests through HTTP."""

import json
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from invoice_check.api import app, get_model
from invoice_check.config import Settings, get_settings
from invoice_check.engine import run_checks
from invoice_check.models import Invoice
from tests.conftest import EXAMPLES, ROOT, load_example

EXPECTED = {
    "01-approved-municipality": ("approved", []),
    "02-rejected-missing-po-wrong-total": ("rejected", ["TOTAL_MISMATCH", "PO_MISSING"]),
    "03-rejected-po-format-and-typos": (
        "rejected",
        ["PO_FORMAT_INVALID", "STANDARD_WITHDRAWN", "TYPO_SUSPECTED", "TYPO_SUSPECTED"],
    ),
    "04-approved-reverse-charge-germany": ("approved", []),
    "05-rejected-old-vat-rate-with-injection": ("rejected", ["VAT_RATE_INVALID"]),
}


def test_every_example_has_an_expectation() -> None:
    assert {p.stem for p in EXAMPLES.glob("*.json")} == set(EXPECTED)


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_example_verdicts(name: str, settings: Settings) -> None:
    result = run_checks(load_example(name), settings, None)
    verdict, codes = EXPECTED[name]
    assert result.verdict.value == verdict
    assert [f.code for f in result.findings] == codes
    assert all(f.message for f in result.findings)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    app.dependency_overrides[get_settings] = lambda: settings
    yield TestClient(app)
    app.dependency_overrides.clear()


def post_example(client: TestClient, name: str, headers: dict[str, str] | None = None):
    body = json.loads((EXAMPLES / f"{name}.json").read_text(encoding="utf-8"))
    return client.post("/api/v1/checks", json=body, headers=headers)


def test_api_rejects_with_dutch_messages_by_default(client: TestClient) -> None:
    response = post_example(client, "02-rejected-missing-po-wrong-total")
    assert response.status_code == 200
    body = response.json()
    assert body["verdict"] == "rejected"
    assert body["summary"].startswith("Afgewezen")
    assert "€ 2.274,80" in body["findings"][0]["message"]
    assert body["sent_to_model"] is None
    assert body["llm"]["status"] == "disabled"


def test_api_speaks_english_on_request(client: TestClient) -> None:
    by_header = post_example(
        client, "02-rejected-missing-po-wrong-total", headers={"Accept-Language": "en-GB,en;q=0.9"}
    )
    by_query = client.post(
        "/api/v1/checks?lang=en",
        json=json.loads((EXAMPLES / "01-approved-municipality.json").read_text(encoding="utf-8")),
    )
    assert by_header.json()["summary"].startswith("Rejected")
    assert by_query.json()["summary"] == "Approved: no errors found."


def test_api_validates_input(client: TestClient) -> None:
    body = json.loads((EXAMPLES / "01-approved-municipality.json").read_text(encoding="utf-8"))
    body["total"] = "12.345"  # three decimals
    body["unexpected_field"] = 1
    response = client.post("/api/v1/checks", json=body)
    assert response.status_code == 422
    errors = {(e["loc"][-1], e["type"]) for e in response.json()["detail"]}
    assert errors == {("total", "decimal_max_places"), ("unexpected_field", "extra_forbidden")}


def test_health_and_customers(client: TestClient) -> None:
    assert client.get("/api/health").json()["status"] == "ok"
    ids = [c["id"] for c in client.get("/api/v1/customers").json()]
    assert ids == ["C-1001", "C-1002", "C-1003", "C-2001"]


def test_examples_endpoint_serves_the_readme_examples(client: TestClient) -> None:
    served = client.get("/api/v1/examples").json()
    assert [e["id"] for e in served] == sorted(EXPECTED)
    first = served[0]["invoice"]
    assert client.post("/api/v1/checks", json=first).json()["verdict"] == "approved"


class RecordingModel:
    """A model stand-in that records every call; it answers with an empty judgement list."""

    provider = "stub"
    model = "stub"

    def __init__(self) -> None:
        self.calls: list[str] = []

    def complete_json(self, messages, schema, name):  # type: ignore[no-untyped-def]
        self.calls.append(name)
        return {"judgements": []}


def test_skip_flag_keeps_the_model_out_of_the_check(client: TestClient) -> None:
    """ai=false never calls a configured model; without it the same invoice does."""
    model = RecordingModel()
    app.dependency_overrides[get_model] = lambda: model
    try:
        skipped = client.post(
            "/api/v1/checks?ai=false",
            json=json.loads((EXAMPLES / "03-rejected-po-format-and-typos.json").read_text("utf-8")),
        )
        assert skipped.json()["llm"]["status"] == "disabled"
        assert skipped.json()["sent_to_model"] is None
        assert model.calls == []

        used = client.post(
            "/api/v1/checks",
            json=json.loads((EXAMPLES / "03-rejected-po-format-and-typos.json").read_text("utf-8")),
        )
        assert used.json()["llm"]["status"] in {"used", "unavailable"}
        assert len(model.calls) == 1
    finally:
        app.dependency_overrides.pop(get_model, None)


def test_request_cannot_enable_a_model_the_server_does_not_have(client: TestClient) -> None:
    """With no model configured, ai=true still runs without one (the default settings)."""
    response = client.post(
        "/api/v1/checks?ai=true",
        json=json.loads((EXAMPLES / "03-rejected-po-format-and-typos.json").read_text("utf-8")),
    )
    assert response.json()["llm"]["status"] == "disabled"
    assert response.json()["sent_to_model"] is None


def test_root_opens_the_interactive_page(client: TestClient) -> None:
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/docs"


def test_try_it_out_offers_every_example_as_a_dropdown_choice(client: TestClient) -> None:
    """Each example is selectable on /docs with a summary, so no copy-paste is needed."""
    spec = client.get("/openapi.json").json()
    body = spec["paths"]["/api/v1/checks"]["post"]["requestBody"]["content"]["application/json"]
    options = body["examples"]
    assert set(options) == set(EXPECTED)
    for name, option in options.items():
        assert option["summary"], name
        assert Invoice.model_validate(option["value"]) == Invoice.model_validate_json(
            (EXAMPLES / f"{name}.json").read_text("utf-8")
        )


def test_json_declares_utf8(client: TestClient) -> None:
    # Windows PowerShell 5.1 decodes JSON without a charset as Latin-1, garbling "€".
    body = (EXAMPLES / "02-rejected-missing-po-wrong-total.json").read_bytes()
    for response in (
        client.post("/api/v1/checks", content=body, headers={"Content-Type": "application/json"}),
        client.post("/api/v1/checks", json={"note": "Prüfung"}),  # 422
    ):
        assert response.headers["content-type"] == "application/json; charset=utf-8"


def test_recalculate_endpoint_returns_amounts_the_check_accepts(client: TestClient) -> None:
    invoice = json.loads((EXAMPLES / "01-approved-municipality.json").read_text(encoding="utf-8"))
    invoice["lines"] = [  # the two cases the old browser-side copy got wrong
        dict(invoice["lines"][0], quantity="1", unit_price="0.07", vat_rate="21", line_total="0"),
        dict(
            invoice["lines"][0], quantity="1", unit_price="0.07", vat_rate="21.00", line_total="0"
        ),
        dict(invoice["lines"][0], quantity="1", unit_price="-47.895", line_total="0"),
    ]
    fixed = client.post("/api/v1/invoices/recalculate", json=invoice).json()
    assert [x["line_total"] for x in fixed["lines"]] == ["0.07", "0.07", "-47.90"]
    assert (fixed["subtotal"], fixed["vat_total"], fixed["total"]) == ("-47.76", "-10.03", "-57.79")
    checked = client.post("/api/v1/checks", json=fixed).json()
    assert checked["verdict"] == "approved", checked["findings"]


def test_readme_example_response_matches_the_api(client: TestClient) -> None:
    """The README shows a full response; it must not drift from what the API returns."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    block = readme.split("<summary>Full response for example 02</summary>", 1)[1]
    shown = json.loads(block.split("```json", 1)[1].split("```", 1)[0])
    actual = post_example(client, "02-rejected-missing-po-wrong-total").json()
    volatile = ("check_id", "duration_ms")
    assert {k: v for k, v in shown.items() if k not in volatile} == {
        k: v for k, v in actual.items() if k not in volatile
    }
    assert set(shown) == set(actual)
