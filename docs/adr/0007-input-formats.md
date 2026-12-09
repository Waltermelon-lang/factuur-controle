# ADR-0007: Input formats: canonical JSON and a web form now; UBL and PDF later

- **Status:** Proposed
- **Date:** 2026-12-08

## Context

A *draft* invoice normally exists as structured data in the billing system before it is rendered. So in production the realistic integration point is structured data: JSON from the ERP, or an e-invoice in UBL.
Reviewers, however, will want to "send an invoice" themselves, and to many people an invoice is a PDF. Dutch B2B e-invoicing (EN 16931, UBL/CII) is announced as mandatory from 2030, and SI-UBL 2.0 / Peppol BIS 3 is already mandatory for invoices to Dutch government bodies.

## Decision

All inputs are converted to **one canonical model** (`Invoice`, a Pydantic model whose field names follow EN 16931 business terms). Only then do the deterministic checks run, so every check has exactly one implementation.

| Input | Status | Conversion | AI? |
|---|---|---|---|
| **JSON** (canonical), `POST /v1/checks` | **Built** | None; validated against the schema | Optional: typo judgement only, on the text fields (ADR-0003) |
| **Web form** in the demo UI | **Built** | Builds canonical JSON; sample invoices preloaded and editable, so reviewers never write JSON by hand | Optional: typo judgement only |
| UBL 2.1 XML (SI-UBL 2.0 / Peppol BIS 3) | Roadmap | Deterministic XPath mapping to `Invoice` | Optional: typo judgement only |
| PDF | Roadmap | Text extracted locally, then the LLM maps it to `Invoice`; extracted values shown for clerk confirmation | Yes: extraction |

**Why UBL and PDF are deferred:**

- **UBL** is valuable for integration, but adds parsing and fixtures without changing the checks. Because of the canonical model, it is a mapping exercise.
- **PDF** is a second AI use, with real costs:
  - The *whole* invoice goes to a model, not just flagged words. This is the one planned exception to the minimisation rule in ADR-0004, and it is accepted only under the conditions below.
  - Extraction errors would mix with real invoice errors.
  - It needs a clerk-confirmation step ("the professional decides").
  - Design when built: arithmetic is still checked by the rules on the extracted numbers, so an extraction error surfaces as a finding and never as a silent approval. Each field carries `source: "extracted"` and a confidence, and there is a separate kill switch.

**What a model receives from a PDF (checked 2026-12-09).** The current docs of the two main providers describe the same process: each page is rendered as an image and its text layer is extracted, and both go to the model together.
- Anthropic: "The system converts each page of the document into an image" and "extracts the text from each page and provides it alongside that page's image" ([PDF support](https://platform.claude.com/docs/en/build-with-claude/pdf-support.md)).
- OpenAI: "the API extracts both text and page images and sends both to models that accept image inputs" ([File inputs](https://developers.openai.com/api/docs/guides/pdf-files)).

So the model's own vision reads the page; a separate OCR tool or a separate vision model in front of it is not needed. Scanned, image-only PDFs are not mentioned in either document. They should go through the same path, but this is measured, not assumed.

**Conditions for tier 3:**
- The route contractually does not train on inputs, and retention is zero where the route allows it. Anthropic's PDF page confirms zero-data-retention eligibility but excludes some models; check which models qualify before a client is quoted.
- A data processing agreement and EU processing, as in ADR-0004.
- A privacy-sensitive client can require a self-hosted model that accepts images instead. Which local models do this is not yet verified.
- The Azure OpenAI EU Data Zone route for PDF or image input is not verified and must be checked before tier 3 is offered on it.

**Reading a PDF does not need AI.** `pypdf` (BSD-3-Clause), `pdfplumber` and `pdfminer.six` (MIT) extract text deterministically. `PyMuPDF` is faster but AGPL-licensed, which is a problem for client deployments. The hard part is *mapping* free text to fields: which number is the total, and which rows are invoice lines. That gives three tiers, cheapest first:

1. **ZUGFeRD / Factur-X PDF** (the German hybrid e-invoice): the structured invoice is embedded as XML inside the PDF. Read it with the `factur-x` library and map it deterministically. No AI.
2. **Known layout** (the company's own invoice template): text extraction plus fixed positions or regular expressions per template (the `invoice2data` approach). No AI.
3. **Unknown layout:** only here does an LLM add value, by mapping the extracted text to the schema, followed by clerk confirmation.

Because the company generates its own invoices, tiers 1 and 2 cover its own PDFs without any AI. Tier 3 is only for PDFs from elsewhere.

## Alternatives considered

| Option | Why not |
|---|---|
| JSON only, no form | The cleanest contract, but reviewers cannot easily "send an invoice". |
| PDF as the primary input now | Error-prone extraction in front of every check, and whole invoices sent to a model by default. |
| UBL now | Strong integration signal, but beyond the pilot scope; deferred, not dropped. |

## Consequences

- The time-boxed core stays small: JSON API, rules, typo judgement, tests. The web form is clearly marked as an extra.

## Sources

- https://kpmg.com/us/en/taxnewsflash/news/2026/09/netherlands-mandatory-e-invoicing-digital-reporting-proposed-b2b-transactions.html
- https://platform.claude.com/docs/en/build-with-claude/pdf-support.md (checked 2026-12-09; no last-updated date shown)
- https://developers.openai.com/api/docs/guides/pdf-files (checked 2026-12-09; no last-updated date shown)
