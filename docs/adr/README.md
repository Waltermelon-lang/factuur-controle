# Architecture Decision Records

Every significant choice has its own record in [MADR](https://adr.github.io/madr/) style: context, decision, alternatives considered, and consequences.
The README's "top 5 choices" summarises the most important ones and links here.

Status flow: `Proposed` → `Accepted` → (`Superseded by ADR-xxxx` | `Rejected`).
Every record here is a proposal to the client: nothing is accepted until the client decides. Once accepted, a record is not edited; a changed decision gets a new ADR that supersedes the old one.

| ADR | Title | Status |
|---|---|---|
| [0001](0001-rules-first-ai-only-for-language.md) | Deterministic rules for amounts, VAT and PO; AI only where language is ambiguous | Proposed |
| [0002](0002-api-first-python-fastapi.md) | API-first in Python (3.12–3.14) + FastAPI; Next.js as a thin demo client | Proposed |
| [0003](0003-spelling-dictionary-then-llm.md) | Spelling: dictionary and glossary flag candidates, LLM judges them | Proposed |
| [0004](0004-llm-provider-and-data-minimisation.md) | LLM provider per environment, and data minimisation | Proposed |
| [0005](0005-storage-audit-and-customer-rules.md) | Customer rules as data now; audit trail in EU Postgres for production | Proposed |
| [0006](0006-test-strategy-and-ci-cost.md) | Test strategy and cost-aware CI | Proposed |
| [0007](0007-input-formats.md) | Input formats: canonical JSON and a web form now; UBL and PDF later | Proposed |
| [0008](0008-clerk-facing-messages.md) | Clerk-facing messages: stable codes, Dutch default, English option | Proposed |
| [0009](0009-withdrawn-standards-from-iso-open-data.md) | Flag withdrawn ISO standards with a lookup in ISO Open Data | Proposed |
| [0010](0010-recommended-fixes-and-review-deadline.md) | Recommended fixes with a review window; after it, only typo findings pass, unchanged | Proposed |

New ADR: copy [`0000-template.md`](0000-template.md).
