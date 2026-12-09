# Roadmap

What is built, what was deliberately left out of the pilot scope, and what production would need.
Each item links to the decision behind it where there is one.

**Legend:** ✅ built · 🟡 partial / demo-grade · ⬜ not built yet

## Core: pilot scope

| | Item | Notes |
|---|---|---|
| ✅ | Canonical `Invoice` model and `POST /v1/checks` (JSON) | [ADR-0007](docs/adr/0007-input-formats.md) |
| ✅ | Amount checks (line totals, subtotal, VAT, grand total) | `Decimal`, rounding per line; [ADR-0001](docs/adr/0001-rules-first-ai-only-for-language.md) |
| ✅ | NL VAT rates by invoice date, exempt state, EU B2B reverse charge | [ADR-0001](docs/adr/0001-rules-first-ai-only-for-language.md) |
| ✅ | Customer number checked against the buyer; PO check per customer (required + pattern) | Seeded from YAML |
| ✅ | Typo check NL/EN/DE with masking and domain glossary | [ADR-0003](docs/adr/0003-spelling-dictionary-then-llm.md) |
| ✅ | Withdrawn ISO standards cited on the invoice (correctly spelled but outdated), from ISO Open Data | Extra, beyond the pilot scope; [ADR-0009](docs/adr/0009-withdrawn-standards-from-iso-open-data.md) |
| ✅ | LLM judgement on typo candidates (Ollama locally), with deterministic guards; measured in `tests/llm_eval` | [ADR-0004](docs/adr/0004-llm-provider-and-data-minimisation.md) |
| ✅ | Verdict with per-finding code and Dutch/English message | [ADR-0008](docs/adr/0008-clerk-facing-messages.md) |
| ✅ | `sent_to_model` in every response | Transparency |
| ✅ | Runs on the reviewer's laptop: Docker Compose (API + form), uv or pip; macOS, Windows, Linux | Fresh-clone tested; CI builds the images and runs on macOS and Windows; [ADR-0002](docs/adr/0002-api-first-python-fastapi.md) |
| ✅ | README: install, run, 3–5 example invoices with responses, five key choices, AI tools used | |
| ✅ | Architecture drawing: built vs. needed for production | [README](README.md#production-architecture) |
| ✅ | Tests: unit, property-based, contract per finding code, examples, hardening, HTTP; mutation score 91% — 214 tests, plus 3 model evaluations. | [ADR-0006](docs/adr/0006-test-strategy-and-ci-cost.md) |

## Extras

| | Item | Notes |
|---|---|---|
| ✅ | Web form / editor with sample invoices; amounts recalculated by the API, never in the browser | Next.js; [ADR-0007](docs/adr/0007-input-formats.md) |
| 🟡 | CI: fast suite on every PR; LLM eval only on merge to `main` and on relevant paths | [ADR-0006](docs/adr/0006-test-strategy-and-ci-cost.md) |

## Later: towards production

**Integration**
- ⬜ UBL 2.1 input (SI-UBL 2.0 / Peppol BIS 3) with deterministic mapping to the canonical model ([ADR-0007](docs/adr/0007-input-formats.md)).
- ⬜ PDF upload: local text extraction, LLM mapping, clerk confirmation of the extracted values ([ADR-0007](docs/adr/0007-input-formats.md)).
- ⬜ Customer rules from the source system (ERP/CRM) instead of our own config.
- ⬜ Invocation from the billing process: synchronously before sending, or as a step in a workflow (n8n, or a low-code business app).
- ⬜ Scanned PDFs: OCR or a vision model.
- ⬜ Peppol access-point integration once Dutch B2B e-invoicing becomes mandatory.

**Quality and language**
- ⬜ Grow the labelled typo set (now 16 words) from real clerk decisions; re-tune or drop guard 3 on that evidence.
- ⬜ Compare models on the same eval (e.g. `qwen3:8b`, Mistral Small on Scaleway) before choosing the production model.
- ⬜ Clerk feedback loop: "not an error" goes into a reviewed glossary ([ADR-0005](docs/adr/0005-storage-audit-and-customer-rules.md)).
- ⬜ Recommended fixes the billing system can apply, accepted or rejected by a clerk within a review window (default 7 days). When the window expires, typo findings pass with the text unchanged; amount, VAT, PO and other findings go to a named owner. Later, automatic approval based on a confidence measured against real outcomes and on the cost of a wrong fix, once a finding type has enough outcome data (clerk decisions, plus credit notes and corrections from the ERP). Proposed, the client decides the scope ([ADR-0010](docs/adr/0010-recommended-fixes-and-review-deadline.md)). Today every message already states the fix as text.
- ⬜ A self-hosted LanguageTool server (also grammar) next to, or instead of, the dictionary.
- ⬜ Presidio with NL/DE models for PII masking.
- ⬜ German VAT rules (19/7 %) and the German reverse-charge wording ("Steuerschuldnerschaft des Leistungsempfängers").
- ⬜ German message catalogue.
- ⬜ Scheduled rebuild of the withdrawn-standards table (weekly CI job that opens a pull request on change) ([ADR-0009](docs/adr/0009-withdrawn-standards-from-iso-open-data.md)).
- ⬜ Status of NEN, DIN and EN standards from a licensed source (NEN Connect, DIN Media), and agreed transition periods per customer.
- ⬜ Domain terminology beyond spelling: a termbase the billing team owns (preferred terms, e.g. *kalibratie* vs *ijking*), checked against the ERP service catalogue.
- ⬜ An agreed error margin per check (how many real errors must be caught, how many false alarms are acceptable), and who decides that.

**Operations and governance**
- 🟡 Container image for production deployment (e.g. Azure Container Apps): the local Docker image is the starting point; registry, image scanning and deployment still to do.
- ⬜ An owner per check and per model, monitoring of how often clerks override the tool, and a kill switch per component.
- ⬜ Production LLM: Azure OpenAI EU Data Zone under a DPA, behind a private endpoint. Or a **self-hosted model on an EU GPU** for high volume, or where no external processor is allowed; it uses the same adapter, so no code change.
- ⬜ Authentication (OAuth2 client credentials / Entra ID), role-based authorisation, secrets in a vault.
- 🟡 Observability: every response has a `check_id`, each check logs one line (id, verdict, codes, model status, duration; never invoice text), and a failed model call logs why. Still to do: structured (JSON) logs shipped centrally, tracing, tokens and cost per check.
- ⬜ Fast spelling suggestions at scale: a precomputed SymSpell-style index or LanguageTool instead of searching two edits per word (worst case now ~9 s per crafted request, ADR-0003); request size and rate limits at the gateway.
- ⬜ Retention per statutory rules; a DPIA and an EU AI Act classification on record.
- ⬜ Versioned rule sets and prompts, with an eval run as a release gate.

## Deliberately not done

- **No whole-invoice LLM verdict.** Less data leaves the system, and results are reproducible ([ADR-0001](docs/adr/0001-rules-first-ai-only-for-language.md)).
- **No agent framework (LangChain/LangGraph).** Two narrow, bounded model calls need no orchestration. Worth revisiting when multi-step flows or tool use appear.
- **No hosted demo.** The pilot asks for a version that runs on each reviewer's laptop at no cost, so there is no public deployment, database or access control to build ([ADR-0002](docs/adr/0002-api-first-python-fastapi.md)).
- **No audit database.** Every response already carries what the trail would store; Postgres is the production step ([ADR-0005](docs/adr/0005-storage-audit-and-customer-rules.md)).
