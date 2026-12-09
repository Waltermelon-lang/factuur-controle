# ADR-0008: Clerk-facing messages: stable codes, Dutch default, English option

- **Status:** Proposed
- **Date:** 2026-12-08

## Context

The verdict's reasons are read by billing clerks at a company operating in the Netherlands and Germany. The codebase is in English.

## Decision

- Every finding has a **stable machine code** (e.g. `VAT_TOTAL_MISMATCH`, `PO_MISSING`, `PO_FORMAT`, `TYPO`) plus structured fields (`field`, `expected`, `actual`).
- The human-readable message comes from a **message catalogue** keyed by code, with `nl` as the default and `en` selected via `Accept-Language`. German can be added from the same catalogue.
- Messages say what is wrong, where, and what to do. Example: *"Het totaal klopt niet: verwacht € 1.210,00 (subtotaal € 1.000,00 + 21% btw), op de factuur staat € 1.200,00. Pas het totaal aan."*

## Alternatives considered

| Option | Why not |
|---|---|
| English only | Consistent with the code, but less realistic for a Dutch billing clerk. |
| NL + EN + DE now | The most realistic for NL/DE, but three catalogues to maintain and test within the pilot scope. On the roadmap. |
| LLM-generated explanations | Not reproducible, and an explanation of a deterministic rule should itself be deterministic. |

## Consequences

- Clients integrate on codes; wording can change without breaking them.
- Tests assert on codes, plus one snapshot per language for the wording.
