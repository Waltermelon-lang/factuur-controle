# ADR-0005: Customer rules as data now; audit trail in EU Postgres for production

- **Status:** Proposed
- **Date:** 2026-12-08

## Context

Customer requirements (PO required, PO format) are configuration the business must be able to manage without a developer. For a financial check, every verdict must also be traceable afterwards: who sent what, which rule-set version decided, and what went to a model.

## Decision

**Built:** customer rules, VAT rates and the glossary are data files in `src/invoice_check/data/` (YAML and text), validated when loaded. Nothing is stored per check; instead every response carries what an audit trail needs: `rule_set_version`, the findings, the model used and `sent_to_model`.

**Production (not built):** an EU-hosted Postgres with two tables, plus clerk feedback later.

| Table | Purpose |
|---|---|
| `customers` | `po_required`, `po_pattern`, `po_example`, country, VAT treatment, and an owner. Synced from the ERP or CRM, which stays the source of truth. |
| `checks` | Audit trail: input hash, verdict, findings, rule-set version, model, `sent_to_model`, the clerk's decision and reason, timestamp. The invoice text itself is not stored, only its hash. |

A clerk feedback loop (`feedback` and `glossary` tables, where "not an error" grows the glossary after review) comes after that.

## Alternatives considered

| Option | Why (not) |
|---|---|
| A database in the local version (SQLite) | Would show the audit trail, but adds a moving part the pilot scope does not ask for; the response already contains every field the trail would store. |
| Rules in code | Simpler to start, but every PO-format change would need a developer and a release. |
| Rules inferred by a model from past invoices | A rule a clerk cannot read is a rule nobody can own. |

## Consequences

- Changing a customer's PO rule is a data change, reviewable in a pull request today and an ERP change in production.
- Today a check has no side effects, so a retried request is harmless (tested). Once checks are stored, a retry must not create a second audit record: the billing system sends an idempotency key (for example the invoice number plus a hash of its content) and a repeat returns the stored result.
- Reference data is validated when the service starts; invalid data stops it there instead of failing on a clerk's request.
- Retention of the audit trail must follow the client's statutory rules (Dutch fiscal retention is seven years for invoices).
